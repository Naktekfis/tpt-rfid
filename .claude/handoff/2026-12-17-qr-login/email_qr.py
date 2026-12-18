"""Sample "QR pribadi" email: builds the HTML (for the canvas and for sending) and, with --send <to>, sends it via the app's SMTP settings in .env.

The QR holds a non-working demo token: this is a look-and-feel test, not a usable credential.
"""

import io
import os
import smtplib
import sys
from email.message import EmailMessage

sys.path.insert(0, "/tmp/claude-1000/s/832471883417/scratchpad/pylib")
import segno  # noqa: E402

NIM = "13323018"
TOKEN = f"ORBIT-QR1.DEMO.{NIM}.tidak-berlaku"
SUBJECT = "QR login Orbit 10.42 (uji coba)"
TEAL, GOLD, CREAM, INK, MUTED = "#0A464E", "#EEB23A", "#F2EAD3", "#0B1F22", "#55666A"
FONT = "Poppins, 'Segoe UI', Arial, sans-serif"


def qr_png() -> bytes:
    buf = io.BytesIO()
    segno.make(TOKEN, error="m").save(buf, kind="png", scale=10, border=2, dark=INK)
    return buf.getvalue()


def html(qr_tag: str) -> str:
    """Table layout with inline styles only: Outlook (ITB mail) ignores max-width, flex and most div styling."""
    td = f"font-family:{FONT};color:{INK}"
    steps = "".join(
        f'<tr><td width="34" valign="top" style="padding:0 0 12px"><table role="presentation" cellpadding="0" cellspacing="0"><tr>'
        f'<td width="24" height="24" align="center" style="{td};border:1px solid {GOLD};color:#9a6b00;font-size:13px;font-weight:700">{n}</td></tr></table></td>'
        f'<td valign="top" style="{td};padding:2px 0 12px;font-size:15px;line-height:22px">{t}</td></tr>'
        for n, t in enumerate(
            [
                "Arahkan QR ini ke kamera kiosk, jarak sekitar 20 cm.",
                "Tunggu nama Anda muncul, ambil alat, lalu tekan <strong>Selesai</strong>.",
            ],
            1,
        )
    )
    return f"""<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{SUBJECT}</title></head>
<body style="margin:0;padding:0;background:{CREAM}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{CREAM}"><tr><td align="center" style="padding:16px 8px">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="width:100%;max-width:560px;background:#ffffff">
 <tr><td style="{td};background:{TEAL};padding:18px 24px;color:#ffffff;font-size:22px;font-weight:700">Orbit<br><span style="font-size:13px;font-weight:400;color:{CREAM}">Lab Fabrikasi TF ITB</span></td></tr>
 <tr><td style="{td};padding:24px 24px 0">
  <p style="margin:0 0 4px;font-size:12px;font-weight:700;letter-spacing:2px;text-transform:uppercase;color:#9a6b00">QR login</p>
  <h1 style="margin:0 0 10px;font-size:22px;line-height:28px;color:{INK}">QR untuk sesi pinjam Anda</h1>
  <p style="margin:0;font-size:15px;line-height:22px">Anda meminta QR login di kiosk pukul 10.42. QR ini hanya untuk satu sesi pinjam dan berlaku 2 menit.</p>
 </td></tr>
 <tr><td align="center" style="padding:20px 24px">
  <table role="presentation" cellpadding="0" cellspacing="0" style="border:1px solid {INK}"><tr><td align="center" style="{td};padding:16px 24px">
   {qr_tag}
   <p style="margin:10px 0 0;font-size:15px;font-weight:700">NIM {NIM}</p>
   <p style="margin:2px 0 0;font-size:13px;color:{MUTED}">Sekali pakai, berlaku sampai 10.44</p>
  </td></tr></table>
 </td></tr>
 <tr><td style="{td};padding:0 24px">
  <p style="margin:0 0 12px;font-size:16px;font-weight:700">Langkah berikutnya</p>
  <table role="presentation" cellpadding="0" cellspacing="0" width="100%">{steps}</table>
 </td></tr>
 <tr><td style="padding:4px 24px 0"><table role="presentation" cellpadding="0" cellspacing="0" width="100%"><tr>
  <td width="3" style="background:{GOLD}"></td>
  <td style="{td};background:{CREAM};padding:12px 14px;font-size:14px;line-height:21px">Tidak merasa meminta QR ini? Abaikan saja, QR batal sendiri. Jangan teruskan email ini: peminjaman tercatat atas nama Anda.</td>
 </tr></table></td></tr>
 <tr><td style="{td};padding:20px 24px 24px;font-size:12px;line-height:18px;color:{MUTED}">Uji coba tampilan: QR di email ini belum bisa dipakai.<br>Email otomatis dari Orbit, Lab Fabrikasi Teknik Fisika ITB. Tidak perlu dibalas.</td></tr>
</table>
</td></tr></table>
</body></html>"""


def send(to: str) -> None:
    from dotenv import dotenv_values  # same parser as the app

    env = {k: v for k, v in dotenv_values("/home/ahmad/tpt-rfid/.env").items() if v is not None}
    if os.environ.get("MAIL_PASSWORD"):  # one-off override, .env untouched
        env["MAIL_PASSWORD"] = os.environ["MAIL_PASSWORD"].replace(" ", "")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = (
        SUBJECT,
        env.get("MAIL_DEFAULT_SENDER") or env["MAIL_USERNAME"],
        to,
    )
    msg.set_content(
        f"QR login Orbit untuk NIM {NIM}: sekali pakai, berlaku 2 menit (uji coba, belum bisa dipakai).\n"
        "Arahkan QR ke kamera kiosk dan tunggu nama Anda muncul.\n"
        "Tidak merasa meminta? Abaikan email ini."
    )
    msg.add_alternative(
        html(
            '<img src="cid:orbitqr" width="220" height="220" alt="QR login" style="display:block;margin:0 auto">'
        ),
        subtype="html",
    )
    msg.get_payload()[1].add_related(
        qr_png(), "image", "png", cid="<orbitqr>", filename="qr-orbit.png"
    )
    port = int(env.get("MAIL_PORT", "587"))
    with smtplib.SMTP(env["MAIL_SERVER"], port, timeout=30) as s:
        if env.get("MAIL_USE_TLS", "true").lower() in ("1", "true", "yes"):
            s.starttls()
        s.login(env["MAIL_USERNAME"], env["MAIL_PASSWORD"])
        s.send_message(msg)
    print("sent to", to)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--send":
        send(sys.argv[2])
    else:
        svg = segno.make(TOKEN, error="m").svg_inline(
            scale=8, border=0, dark=INK, omitsize=True
        )
        svg = svg.replace(
            "<svg ",
            '<svg role="img" aria-label="QR login" style="display:block;width:220px;height:220px;margin:0 auto" ',
            1,
        )
        open(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "email_body.html"),
            "w",
        ).write(html(svg))
