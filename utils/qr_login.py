"""Kiosk QR login: a student without a KTM types the NIM, gets a one-time QR
by email (NIM@mahasiswa.itb.ac.id) and shows it to the kiosk camera.

The QR holds only a random nonce; the row in qr_login_tokens makes it single
use and 2 minutes long, and the kiosk accepts only the nonce it is waiting for
(the QR belongs to that one kiosk flow). No photo is kept.
"""

from __future__ import annotations

import logging
import secrets
import threading
from datetime import datetime, timedelta
from typing import Callable, Optional, Tuple

from utils.helpers import utc_to_wib
from utils.models import QRLoginToken, db
from utils.roster import student_email, valid_nim

logger = logging.getLogger(__name__)

PREFIX = "ORBIT-QR1:"
VALID_SECONDS = 120
SENDS_PER_WINDOW = 3
WINDOW = timedelta(minutes=10)
SCAN_INTERVAL = 0.2  # s between camera frames while a QR is awaited


def qr_png(text: str, scale: int = 10, border: int = 4) -> bytes:
    """PNG of a QR code with OpenCV (QRCodeEncoder, OpenCV >= 4.5.3)."""
    import cv2

    matrix = cv2.QRCodeEncoder.create().encode(text)
    matrix = cv2.resize(
        matrix, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST
    )
    matrix = cv2.copyMakeBorder(
        matrix, *([border * scale] * 4), cv2.BORDER_CONSTANT, value=255
    )
    ok, buf = cv2.imencode(".png", matrix)
    if not ok:
        raise RuntimeError("QR PNG encode failed")
    return buf.tobytes()


def decode_qr(frame) -> str:
    """Text of the QR in a BGR frame, '' when none is readable."""
    import cv2

    text, _points, _ = cv2.QRCodeDetector().detectAndDecode(frame)
    return text or ""


class QRLogin:
    def __init__(
        self,
        app,
        database,
        kiosk,
        camera,
        send_mail: Callable[[str, str, str, str, bytes], None],
        log_email: Optional[Callable] = None,
        clock: Callable[[], datetime] = datetime.utcnow,
    ):
        self.app = app
        self.database = database
        self.kiosk = kiosk
        self.camera = camera
        self.send_mail = send_mail  # (to, subject, text, html, png)
        self.log_email = log_email
        self._clock = clock
        self._lock = threading.Lock()  # one redeem at a time
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ---- request: NIM -> email ----

    def request(self, nim: str) -> Tuple[str, Optional[str]]:
        """Returns (status, email): sent | invalid | not_registered |
        rate_limited | busy | mail_failed. Call inside an app context."""
        nim = (nim or "").strip()
        if not valid_nim(nim):
            return "invalid", None
        if self.kiosk.state_dict().get("state") != "qr_nim":
            return "busy", None  # only from the keypad on screen
        student = self.database.get_student_by_nim(nim)  # soft-deleted -> None
        if student is None:
            self.kiosk.qr_refuse("not_registered")
            return "not_registered", None
        now = self._clock()
        sent = QRLoginToken.query.filter(
            QRLoginToken.nim == nim, QRLoginToken.created_at > now - WINDOW
        ).count()
        if sent >= SENDS_PER_WINDOW:
            return "rate_limited", None
        nonce = secrets.token_urlsafe(18)
        row = QRLoginToken(
            nim=nim,
            nonce=nonce,
            created_at=now,
            expires_at=now + timedelta(seconds=VALID_SECONDS),
        )
        db.session.add(row)
        db.session.commit()
        email = student_email(nim)
        try:
            self.send_mail(email, *self._message(nim, nonce, now, row.expires_at))
        except Exception as exc:  # SMTP/network: report, never crash the request
            logger.warning("QR login mail to %s failed: %s", email, exc)
            self._log(email, student, exc)
            return "mail_failed", None
        self._log(email, student, None)
        self.kiosk.qr_wait(nonce, email, VALID_SECONDS)
        return "sent", email

    def _log(self, email, student, error) -> None:
        if self.log_email is None:
            return
        try:
            self.log_email("qr", email, student.get("name"), None, error)
        except Exception:  # the log must not break the login
            logger.exception("QR login email log failed")

    def _message(self, nim, nonce, created, expires):
        at = utc_to_wib(created).strftime("%H.%M")
        until = utc_to_wib(expires).strftime("%H.%M")
        subject = "QR login Orbit " + at
        text = (
            "QR login Orbit untuk NIM {}: sekali pakai, berlaku sampai {}.\n"
            "Tunjukkan QR ke kamera kiosk dan tunggu nama Anda muncul.\n"
            "Tidak merasa meminta? Abaikan email ini."
        ).format(nim, until)
        return subject, text, email_html(nim, at, until), qr_png(PREFIX + nonce)

    # ---- redeem: camera text -> session ----

    def redeem(self, text: str) -> str:
        """ignored (not an Orbit QR) | session | rejected. Inside an app context."""
        if not text.startswith(PREFIX):
            return "ignored"
        nonce = text[len(PREFIX) :]
        with self._lock:
            if self.kiosk.qr_pending() != nonce:
                self.kiosk.qr_refuse("qr_rejected")
                return "rejected"
            now = self._clock()
            # Atomic single use: only one UPDATE can flip used_at.
            used = QRLoginToken.query.filter(
                QRLoginToken.nonce == nonce,
                QRLoginToken.used_at.is_(None),
                QRLoginToken.expires_at > now,
            ).update({"used_at": now}, synchronize_session=False)
            db.session.commit()
            row = QRLoginToken.query.filter_by(nonce=nonce).first() if used else None
            student = self.database.get_student_by_nim(row.nim) if row else None
            if student is None or not self.kiosk.start_session(student, via="qr"):
                self.kiosk.qr_refuse("qr_rejected")
                return "rejected"
            logger.info("Kiosk: QR login for student %s", student["student_id"])
            return "session"

    def scan_once(self) -> str:
        """Read one camera frame while a QR is awaited."""
        if self.kiosk.qr_pending() is None:
            return "idle"
        frame = self.camera.read()
        if frame is None:
            return "no_frame"
        text = decode_qr(frame)
        if not text:
            return "no_code"
        with self.app.app_context():
            return self.redeem(text)

    # ---- background loop ----

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="qr-login", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                busy = self.scan_once() != "idle"
            except Exception:  # thread boundary: keep scanning
                logger.exception("QR login scan failed")
                busy = False
            self._stop.wait(SCAN_INTERVAL if busy else 0.5)


TEAL, GOLD, CREAM, INK, MUTED = "#0A464E", "#EEB23A", "#F2EAD3", "#0B1F22", "#55666A"
FONT = "Poppins, 'Segoe UI', Arial, sans-serif"


def email_html(nim: str, at: str, until: str) -> str:
    """Table layout with inline styles only: Outlook (ITB mail) ignores max-width,
    flex and most div styling. The QR is the inline image cid:orbitqr."""
    td = "font-family:{};color:{}".format(FONT, INK)
    steps = "".join(
        '<tr><td width="34" valign="top" style="padding:0 0 12px"><table role="presentation" cellpadding="0" cellspacing="0"><tr>'
        '<td width="24" height="24" align="center" style="{td};border:1px solid {gold};color:#9a6b00;font-size:13px;font-weight:700">{n}</td></tr></table></td>'
        '<td valign="top" style="{td};padding:2px 0 12px;font-size:15px;line-height:22px">{t}</td></tr>'.format(
            td=td, gold=GOLD, n=n, t=t
        )
        for n, t in enumerate(
            [
                "Arahkan QR ini ke kamera kiosk, jarak sekitar 20 cm.",
                "Tunggu nama Anda muncul, ambil alat, lalu tekan <strong>Selesai</strong>.",
            ],
            1,
        )
    )
    return """<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>QR login Orbit {at}</title></head>
<body style="margin:0;padding:0;background:{cream}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{cream}"><tr><td align="center" style="padding:16px 8px">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="width:100%;max-width:560px;background:#ffffff">
 <tr><td style="{td};background:{teal};padding:18px 24px;color:#ffffff;font-size:22px;font-weight:700">Orbit<br><span style="font-size:13px;font-weight:400;color:{cream}">Lab Fabrikasi TF ITB</span></td></tr>
 <tr><td style="{td};padding:24px 24px 0">
  <p style="margin:0 0 4px;font-size:12px;font-weight:700;letter-spacing:2px;text-transform:uppercase;color:#9a6b00">QR login</p>
  <h1 style="margin:0 0 10px;font-size:22px;line-height:28px;color:{ink}">QR untuk sesi pinjam Anda</h1>
  <p style="margin:0;font-size:15px;line-height:22px">Anda meminta QR login di kiosk pukul {at}. QR ini hanya untuk satu sesi pinjam dan berlaku 2 menit.</p>
 </td></tr>
 <tr><td align="center" style="padding:20px 24px">
  <table role="presentation" cellpadding="0" cellspacing="0" style="border:1px solid {ink}"><tr><td align="center" style="{td};padding:16px 24px">
   <img src="cid:orbitqr" width="220" height="220" alt="QR login" style="display:block;margin:0 auto">
   <p style="margin:10px 0 0;font-size:15px;font-weight:700">NIM {nim}</p>
   <p style="margin:2px 0 0;font-size:13px;color:{muted}">Sekali pakai, berlaku sampai {until}</p>
  </td></tr></table>
 </td></tr>
 <tr><td style="{td};padding:0 24px">
  <p style="margin:0 0 12px;font-size:16px;font-weight:700">Langkah berikutnya</p>
  <table role="presentation" cellpadding="0" cellspacing="0" width="100%">{steps}</table>
 </td></tr>
 <tr><td style="padding:4px 24px 0"><table role="presentation" cellpadding="0" cellspacing="0" width="100%"><tr>
  <td width="3" style="background:{gold}"></td>
  <td style="{td};background:{cream};padding:12px 14px;font-size:14px;line-height:21px">Tidak merasa meminta QR ini? Abaikan saja, QR batal sendiri. Jangan teruskan email ini: peminjaman tercatat atas nama Anda.</td>
 </tr></table></td></tr>
 <tr><td style="{td};padding:20px 24px 24px;font-size:12px;line-height:18px;color:{muted}">Email otomatis dari Orbit, Lab Fabrikasi Teknik Fisika ITB. Tidak perlu dibalas.</td></tr>
</table>
</td></tr></table>
</body></html>""".format(
        at=at,
        until=until,
        nim=nim,
        steps=steps,
        td=td,
        teal=TEAL,
        gold=GOLD,
        cream=CREAM,
        ink=INK,
        muted=MUTED,
    )
