"""
Admin face login and enrolment.

One attempt at a time reads the station camera in a background thread: the admin
just looks at the camera for a moment, no head movement. Every frame used
must hold exactly one face, big enough and roughly facing the camera; a second
face or the face leaving the camera for long ends the attempt. Each used frame
is embedded and checked by the passive liveness models (utils/liveness.py).
After FRAMES_NEEDED frames, most must be live and most must match the same
enrolled admin with none matching another (login), or all be the same person
(enrolment), so a photo cannot be swapped in for part of the attempt.

Enrolment is guided: a moment to read "Lihat ke kamera", then a 3-2-1
countdown with a short beep from the reader's buzzer on each count and a
longer one ("cekrek") when the capture starts.

A remote admin (phone or PC behind the Cloudflare tunnel) uses its own camera:
the browser posts frames to the attempt (feed) instead of a thread reading the
station camera. Same checks and lockout, no buzzer, and it never cancels a station
attempt. Those frames come from the client, so a virtual camera can replay a
video: remote face login is weaker than at the station and sits behind the
tunnel's email OTP. Phone cameras move and get backlit, which the liveness
model reads as a spoof, so a remote frame that is blurred, dark or lit from
behind is skipped with a hint instead (not at the station: its fixed camera
passes with lower values, measured on the stored login photos). Remote frames
are judged by their own liveness models (FACE_LIVENESS_MODELS_REMOTE) and
need min_live passes. At the station liveness is only logged: mn3 rejected half
of the real logins there. With several faces only the largest one counts.

Failures are logged with a face photo (AdminLoginEvent); repeated login
failures lock face login for a while, so the PIN is the way in. The engine,
liveness, camera, photo encoder and clock are injected, so tests use fakes and
run without cv2.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime, timedelta
from array import array
from collections import deque
from dataclasses import dataclass, field
import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from utils.liveness import yaw
from utils.models import AdminFace, AdminLoginEvent, db

logger = logging.getLogger(__name__)

LOGIN = "login"
ENROLL = "enroll"

REASONS = {
    "spoof": "Wajah tidak lolos pemeriksaan keaslian.",
    "unknown_face": "Wajah tidak dikenali.",
    "timeout": "Waktu habis.",
    "face_lost": "Wajah hilang dari kamera.",
    "cancelled": "Dibatalkan.",
    "camera": "Kamera tidak mengirim gambar.",
    "other_admin": "Wajah ini sudah terdaftar atas nama admin lain.",
    "name_taken": "Nama ini sudah dipakai wajah lain.",
    "face_changed": "Wajah berganti selama pemeriksaan.",
    "error": "Terjadi kesalahan.",
    "poor_image": "Gambar kurang jelas. Tahan kamera diam dengan cahaya dari depan.",
}


class FaceUnavailable(RuntimeError):
    """Face login is off or cannot run (models, camera)."""


class FaceLocked(RuntimeError):
    """Too many failed face logins; use the PIN."""


@dataclass
class FaceSettings:
    frames_needed: int = 6  # frames looked at per attempt (~2 s on the Jetson)
    min_live: int = 4  # remote only: of those, how many must pass liveness
    min_match: int = 5  # login: how many must match the admin (none another)
    enrol_prepare: float = 1.0  # enrolment: time to read the instruction
    enrol_countdown: int = 3  # then 3-2-1, one second each
    match_threshold: Optional[float] = None  # None = engine default
    ambiguous_margin: float = 0.05
    min_face_px: int = 100
    facing_yaw: float = 0.35  # roughly facing the camera
    timeout: float = 20.0  # from the start of the capture
    face_lost_seconds: float = 3.0
    lockout_failures: int = 10  # generous: a cool-down, not a punishment
    lockout_window: float = 600.0
    lockout_seconds: float = 60.0
    # Remote frames only; first guesses from 4 phone attempts, tune from the log.
    remote_min_sharpness: float = 100.0
    remote_min_light: float = 70.0
    remote_max_backlight: float = 1.9

CONSUME_WINDOW = 15.0  # seconds a passed login can still become a session
PHOTO_DAYS = 30  # login-event photos older than this are dropped
PHOTO_KEEP = 500  # and only this many of the newest photos are kept


@dataclass
class Attempt:
    id: str
    mode: str
    started: float
    name: Optional[str] = None  # enrol: the new admin; login: who matched
    state: str = "running"  # running | passed | failed
    reason: Optional[str] = None
    hint: Optional[str] = None
    consumed: bool = False  # login passed and turned into a session
    finished: float = 0.0  # clock time the attempt ended
    frames: List[Tuple[Any, bool]] = field(default_factory=list)  # (embedding, live)
    scores: Dict[str, List[float]] = field(default_factory=dict)  # per liveness model
    last_face_at: Optional[float] = None
    photo: Optional[bytes] = None
    needed: int = 6
    capture_from: float = 0.0  # enrolment: frames are used from this time on
    countdown: Optional[int] = None  # 3, 2, 1 while counting down
    distance: Optional[float] = None  # login: median distance to the best admin
    remote: bool = False  # frames come from the browser's camera (feed)
    poor: int = 0  # remote frames skipped for image quality
    quality: List[Tuple[float, float, float]] = field(default_factory=list)
    busy: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def instruction(self) -> str:
        if self.state == "passed":
            return "Berhasil."
        if self.state == "failed":
            return REASONS.get(self.reason or "", "Gagal.")
        if self.countdown:
            return str(self.countdown)
        if self.mode == ENROLL and self.frames:
            return "Tahan…"
        return "Lihat ke kamera"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "attempt_id": self.id,
            "mode": self.mode,
            "state": self.state,
            "instruction": self.instruction,
            "hint": self.hint,
            "progress": min(1.0, len(self.frames) / max(1, self.needed)),
            "reason": self.reason,
            "countdown": self.countdown,
            "name": self.name if self.state == "passed" else None,
            "remote": self.remote,
        }


def pack(vec) -> bytes:
    return array("f", [float(v) for v in vec]).tobytes()


def unpack(blob: bytes) -> List[float]:
    out = array("f")
    out.frombytes(blob)
    return list(out)


class FaceAuth:
    def __init__(
        self,
        app,
        camera,
        engine=None,
        liveness=None,
        settings: Optional[FaceSettings] = None,
        unavailable: Optional[str] = None,
        photo: Optional[Callable[[Any, Any], Optional[bytes]]] = None,
        clock: Callable[[], float] = time.monotonic,
        threaded: bool = True,
        beep: Optional[Callable[..., None]] = None,
        quality: Optional[Callable[[Any, Any], Tuple[float, float, float]]] = None,
        remote_liveness=None,
    ):
        self.app = app
        self.camera = camera
        self.engine = engine
        self.liveness = liveness
        self.remote_liveness = remote_liveness or liveness  # phone/PC cameras
        self.settings = settings or FaceSettings()
        self.unavailable = unavailable or (
            None if engine and liveness else "Model wajah tidak tersedia."
        )
        self._photo = photo
        self._beep = beep
        self._quality = quality
        self._clock = clock
        self._threaded = threaded
        self._lock = threading.Lock()
        self._attempts: Dict[str, Attempt] = {}
        self._running: Optional[Attempt] = None
        self._failures: deque = deque()
        self._locked_until = 0.0
        # A remote client must not be able to keep the station locked.
        self._remote_failures: deque = deque()
        self._remote_locked_until = 0.0

    @property
    def available(self) -> bool:
        return self.unavailable is None

    @property
    def threshold(self) -> float:
        t = self.settings.match_threshold
        return t if t is not None else self.engine.threshold

    def locked_for(self, remote: bool = False) -> float:
        """Seconds face login stays locked (0 = open), separately for remote."""
        until = self._remote_locked_until if remote else self._locked_until
        return max(0.0, until - self._clock())

    # ---------- Attempts ----------

    def start(
        self, mode: str, name: Optional[str] = None, remote: bool = False
    ) -> Attempt:
        if not self.available:
            raise FaceUnavailable(self.unavailable)
        if mode == LOGIN and self.locked_for(remote) > 0:
            raise FaceLocked()
        now = self._clock()
        s = self.settings
        attempt = Attempt(
            id=uuid.uuid4().hex,
            mode=mode,
            started=now,
            name=name if mode == ENROLL else None,
            needed=s.frames_needed,
            capture_from=now + s.enrol_prepare + s.enrol_countdown
            if mode == ENROLL
            else now,
            remote=remote,
        )
        with self._lock:
            self._attempts[attempt.id] = attempt
            for old in list(self._attempts)[:-10]:
                del self._attempts[old]
            if remote:  # no camera to share: the browser feeds frames
                return attempt
            if self._running is not None:  # one camera: the newest attempt wins
                self._fail(self._running, "cancelled")
            self._running = attempt
        if self._threaded:
            threading.Thread(
                target=self._run, args=(attempt,), name="face-login", daemon=True
            ).start()
        else:
            self._run(attempt)
        return attempt

    def get(self, attempt_id: Optional[str]) -> Optional[Attempt]:
        with self._lock:
            return self._attempts.get(attempt_id or "")

    def cancel(self, attempt_id: Optional[str]) -> None:
        with self._lock:
            attempt = self._attempts.get(attempt_id or "")
            if attempt is not None and attempt.state == "running":
                self._fail(attempt, "cancelled")

    def consume(self, attempt_id: Optional[str]) -> Optional[str]:
        """Admin name of a passed, unused login attempt (once), else None."""
        with self._lock:
            a = self._attempts.get(attempt_id or "")
            if a is None or a.mode != LOGIN or a.state != "passed" or a.consumed:
                return None
            if self._clock() - a.finished > CONSUME_WINDOW:
                return None
            a.consumed = True
            return a.name

    def feed(self, attempt: Attempt, frame) -> None:
        """Feed one frame from a remote browser's camera to its attempt."""
        if not attempt.busy.acquire(blocking=False):
            return  # the previous frame is still being checked: drop this one
        try:
            if attempt.state != "running":
                return
            if self._clock() - attempt.capture_from > self.settings.timeout:
                self._finish(
                    attempt, False, "poor_image" if attempt.poor else "timeout"
                )
                return
            self.step(attempt, frame)
        except Exception:  # request boundary: OpenCV can raise anything
            logger.exception("Remote face attempt failed")
            self._finish(attempt, False, "error")
        finally:
            attempt.busy.release()

    def _run(self, attempt: Attempt) -> None:
        try:
            while attempt.state == "running":
                if self._clock() - attempt.capture_from > self.settings.timeout:
                    self._finish(attempt, False, "timeout")
                    break
                frame = self.camera.read()
                if frame is None:
                    if not self._threaded:  # mock camera ran out of frames
                        self._finish(attempt, False, "camera")
                        break
                    time.sleep(0.05)
                    continue
                self.step(attempt, frame)
                if self._threaded:
                    time.sleep(0.05)  # about the camera frame rate
        except Exception:  # thread boundary: OpenCV can raise anything
            logger.exception("Face attempt failed")
            self._finish(attempt, False, "error")

    def step(self, attempt: Attempt, frame) -> None:
        """Feed one camera frame to a running attempt."""
        s = self.settings
        now = self._clock()
        if now < attempt.capture_from:
            self._count_down(attempt, now)
            return
        if attempt.countdown is not None:  # the capture starts now: "cekrek"
            attempt.countdown = None
            self._buzz(attempt, active=6, silent=1, times=1)
        detected = self.engine.detect(frame)
        # Small faces (far in the background) are ignored altogether; of the
        # rest only the largest (closest, detect() sorts them) counts.
        faces = [f for f in detected if min(f.box[2], f.box[3]) >= s.min_face_px]
        if not faces:
            attempt.hint = "Mendekat ke kamera" if detected else None
            if (
                attempt.last_face_at is not None
                and now - attempt.last_face_at > s.face_lost_seconds
            ):
                self._finish(attempt, False, "face_lost")
            return
        face = faces[0]
        attempt.last_face_at = now
        if abs(yaw(face.landmarks)) > s.facing_yaw:
            attempt.hint = "Hadapkan wajah ke kamera"
            return
        hint = self._poor_image(attempt, frame, face)
        if hint:
            attempt.hint = hint
            attempt.poor += 1
            return
        attempt.hint = None
        if attempt.photo is None and self._photo is not None:
            attempt.photo = self._photo(frame, face)
        liveness = self.remote_liveness if attempt.remote else self.liveness
        live, scores = liveness.check(frame, face)
        for model, value in scores.items():
            attempt.scores.setdefault(model, []).append(float(value))
        attempt.frames.append((self.engine.embed(frame, face), bool(live)))
        if len(attempt.frames) >= s.frames_needed:
            self._decide(attempt)

    def _poor_image(self, attempt: Attempt, frame, face) -> Optional[str]:
        """Hint when a remote frame is too poor to judge (and log the values)."""
        if self._quality is None:
            return None
        sharp, light, back = self._quality(frame, face)
        attempt.quality.append((sharp, light, back))
        s = self.settings
        if not attempt.remote:
            return None
        if back > s.remote_max_backlight:
            return "Cahaya di belakangmu terlalu terang, cari cahaya dari depan"
        if light < s.remote_min_light:
            return "Wajah terlalu gelap, cari tempat yang lebih terang"
        if sharp < s.remote_min_sharpness:
            return "Tahan kamera tetap diam"
        return None

    def _count_down(self, attempt: Attempt, now: float) -> None:
        left = attempt.capture_from - now
        count = math.ceil(left) if left <= self.settings.enrol_countdown else None
        if count and count != attempt.countdown:
            self._buzz(attempt, active=2, silent=1, times=1)
        attempt.countdown = count

    def _buzz(self, attempt: Attempt, **pattern) -> None:
        if self._beep is None or attempt.remote:  # the buzzer is at the station
            return
        try:
            self._beep(**pattern)
        except Exception:  # a buzzer fault must not end the enrolment
            logger.exception("Enrolment beep failed")

    def _decide(self, attempt: Attempt) -> None:
        s = self.settings
        # Station: liveness is logged only. On this webcam mn3 rejected half the
        # real logins and earlier passed print/screen at 0.99 (2026-12-04 log).
        live = sum(1 for _, ok in attempt.frames if ok)
        if attempt.remote and live < s.min_live:
            self._finish(attempt, False, "spoof")
            return
        vecs = [v for v, _ in attempt.frames]
        gallery = self._gallery()
        if attempt.mode == LOGIN:
            if gallery:
                best = sorted(
                    min(self.engine.distance(v, g) for _, g in gallery) for v in vecs
                )
                attempt.distance = best[len(best) // 2]
            name = self._match(vecs, gallery, need=s.min_match)
            if name is None:
                self._finish(attempt, False, "unknown_face")
                return
            attempt.name = name
            self._finish(attempt, True, None)
            return
        if not self._close_to(vecs[:1], vecs, self.threshold):
            self._finish(attempt, False, "face_changed")
            return
        own = [(n, v) for n, v in gallery if n == attempt.name]
        if own and self._match(vecs, own, need=s.min_match) != attempt.name:
            self._finish(attempt, False, "name_taken")
            return
        others = [(n, v) for n, v in gallery if n != attempt.name]
        if others and self._match(vecs, others, need=1):
            self._finish(attempt, False, "other_admin")
            return
        self._finish(attempt, True, None, store=vecs)

    def _close_to(self, reference, vecs, limit: float) -> bool:
        """Every vector is within `limit` of its nearest reference vector."""
        return bool(reference) and all(
            min(self.engine.distance(v, r) for r in reference) <= limit for v in vecs
        )

    def _match(self, vecs, gallery, need: int) -> Optional[str]:
        """The admin at least `need` embeddings match while no embedding matches
        another admin (need=1: the first admin any embedding matches), else None.
        Ambiguous best/second-best counts as no match for that embedding."""
        names = []
        for vec in vecs:
            best: Dict[str, float] = {}
            for name, stored in gallery:
                d = self.engine.distance(vec, stored)
                if name not in best or d < best[name]:
                    best[name] = d
            ranked = sorted(best.items(), key=lambda kv: kv[1])
            ok = (
                bool(ranked)
                and ranked[0][1] <= self.threshold
                and not (
                    len(ranked) > 1
                    and ranked[1][1] - ranked[0][1] < self.settings.ambiguous_margin
                )
            )
            if need <= 1 and ok:
                return ranked[0][0]
            if ok:
                names.append(ranked[0][0])
        if len(set(names)) == 1 and len(names) >= need:
            return names[0]
        return None

    def _fail(self, attempt: Attempt, reason: str) -> None:
        attempt.state = "failed"
        attempt.reason = reason
        if self._running is attempt:
            self._running = None

    def _finish(
        self, attempt: Attempt, ok: bool, reason: Optional[str], store=None
    ) -> None:
        with self._lock:
            if attempt.state != "running":
                return
            attempt.finished = self._clock()
            if ok:
                attempt.state = "passed"
                if self._running is attempt:
                    self._running = None
            else:
                self._fail(attempt, reason or "error")
            # Per-model liveness means, for calibrating the thresholds from the log.
            logger.info(
                "Face %s%s %s%s, liveness %s, distance %s (threshold %.3f), "
                "quality %s, skipped %d",
                attempt.mode,
                " (remote)" if attempt.remote else "",
                "passed" if ok else "failed",
                f" ({reason})" if reason else "",
                {m: round(sum(v) / len(v), 3) for m, v in attempt.scores.items()},
                None if attempt.distance is None else round(attempt.distance, 3),
                self.threshold,
                [round(sum(q) / len(q), 2) for q in zip(*attempt.quality)] or None,
                attempt.poor,
            )
            # A passer-by in the picture is bad luck, not an attack attempt.
            if (
                attempt.mode == LOGIN
                and not ok
                and reason != "cancelled"
            ):
                self._note_failure(attempt.remote)
        with self.app.app_context():
            if store:
                engine = self.engine.name
                db.session.add_all(
                    AdminFace(name=attempt.name, engine=engine, vector=pack(v))
                    for v in store
                )
            db.session.add(
                AdminLoginEvent(
                    method="face" if attempt.mode == LOGIN else "enroll",
                    success=ok,
                    admin_name=attempt.name,
                    reason=reason,
                    photo=attempt.photo,
                )
            )
            db.session.flush()
            # Keep the audit rows, drop old photos (privacy, disk).
            cutoff = datetime.utcnow() - timedelta(days=PHOTO_DAYS)
            keep = (
                db.session.query(AdminLoginEvent.id)
                .filter(AdminLoginEvent.photo.isnot(None))
                .order_by(AdminLoginEvent.id.desc())
                .offset(PHOTO_KEEP)
                .limit(1)
                .scalar()
            )
            old = AdminLoginEvent.photo.isnot(None) & (AdminLoginEvent.at < cutoff)
            if keep is not None:
                old = old | (
                    AdminLoginEvent.photo.isnot(None) & (AdminLoginEvent.id <= keep)
                )
            AdminLoginEvent.query.filter(old).update(
                {"photo": None}, synchronize_session=False
            )
            db.session.commit()

    def _note_failure(self, remote: bool = False) -> None:
        s = self.settings
        now = self._clock()
        failures = self._remote_failures if remote else self._failures
        failures.append(now)
        while failures and now - failures[0] > s.lockout_window:
            failures.popleft()
        if len(failures) >= s.lockout_failures:
            if remote:
                self._remote_locked_until = now + s.lockout_seconds
            else:
                self._locked_until = now + s.lockout_seconds
            failures.clear()
            logger.warning(
                "Face login locked for %.0f s after repeated failures",
                s.lockout_seconds,
            )

    # ---------- Enrolled admins ----------

    def _gallery(self) -> List[Tuple[str, List[float]]]:
        with self.app.app_context():
            rows = AdminFace.query.filter_by(engine=self.engine.name).all()
            return [(r.name, unpack(r.vector)) for r in rows]


def list_admin_faces(engine: Optional[str] = None) -> List[Dict[str, Any]]:
    """Enrolled admins: name, number of embeddings, first enrolment (UTC).
    With `engine`, only faces enrolled with that recognizer (the others
    cannot log in and must be enrolled again)."""
    query = db.session.query(
        AdminFace.name,
        db.func.count(AdminFace.id),
        db.func.min(AdminFace.created_at),
    )
    if engine is not None:
        query = query.filter(AdminFace.engine == engine)
    rows = query.group_by(AdminFace.name).order_by(AdminFace.name).all()
    return [{"name": n, "samples": c, "created_at": t} for n, c, t in rows]


def delete_admin_face(name: str) -> int:
    count = AdminFace.query.filter_by(name=name).delete()
    db.session.commit()
    return count


def log_pin_login(success: bool) -> None:
    db.session.add(
        AdminLoginEvent(
            method="pin", success=success, reason=None if success else "wrong_pin"
        )
    )
    db.session.commit()


def build_face_auth(app, camera, beep=None) -> FaceAuth:
    """FaceAuth from config; unavailable (with a reason) when off or models fail."""
    cfg = app.config
    settings = FaceSettings(match_threshold=cfg.get("FACE_MATCH_THRESHOLD"))
    if not cfg.get("FACE_LOGIN_ENABLED", False):
        return FaceAuth(
            app, camera, settings=settings, unavailable="Login wajah dimatikan."
        )
    if not cfg.get("CAMERA_ENABLED", False):
        return FaceAuth(
            app, camera, settings=settings, unavailable="Kamera tidak aktif."
        )
    from utils.face import FaceModelsMissing, create_engine, portrait_jpeg
    from utils.liveness import Liveness, LivenessUnavailable, image_quality

    model_dir = cfg.get("FACE_MODEL_DIR", "models/face")
    try:
        engine = create_engine(model_dir, cfg.get("FACE_RECOGNIZER", "arcface_mbf"))
        liveness = Liveness(model_dir, cfg.get("FACE_LIVENESS_MODELS", "mn3:0.3"))
        remote_spec = cfg.get("FACE_LIVENESS_MODELS_REMOTE", "minifas_se:0.5")
        remote_liveness = Liveness(model_dir, remote_spec)
    except (FaceModelsMissing, LivenessUnavailable, ValueError) as exc:
        logger.warning("Face login unavailable: %s", exc)
        return FaceAuth(
            app, camera, settings=settings, unavailable="Model wajah tidak tersedia."
        )
    logger.info(
        "Face login on (%s, liveness %s, remote %s)",
        engine.name,
        cfg.get("FACE_LIVENESS_MODELS", "mn3:0.3"),
        remote_spec,
    )
    return FaceAuth(
        app,
        camera,
        engine,
        liveness,
        settings,
        photo=portrait_jpeg,
        beep=beep,
        quality=image_quality,
        remote_liveness=remote_liveness,
    )
