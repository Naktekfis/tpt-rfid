"""Short-lived tokens for phone passkey login (routes/phone_routes.py).

Station token: the station shows it as a QR (/p/<token>) while the station is
in qr_login. It is valid 30 s for fetching options and is used once: the first
successful verify consumes it. A rotated or used token is remembered a few
minutes so a late scan reads "expired" instead of "unknown". It belongs to one
opening of the QR screen (Station.qr_flow) and is worthless once that is left.

Link token: an admin links a student's phone (/t/<token>), valid 120 s and
bound to the admin browser (capture_owner) for status polling. During
registration the account does not exist yet: the link carries the NIM (or the
reserved NM id) and name, and the verified passkey waits in the link until
/api/register takes it.

Challenges belong to one token and outlive it a little (120 s), so a student
who scanned in time can still finish Face ID / fingerprint. Everything is in
memory: a restart drops pending logins, which only means scanning again.
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

STATION_SECONDS = 30.0
LINK_SECONDS = 120.0
CHALLENGE_SECONDS = 120.0
RECENT_SECONDS = 300.0  # rotated/used station tokens still count as "expired"
PENDING_SECONDS = 1800.0  # a passkey made during registration waits this long for Daftar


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


@dataclass
class _Station:
    expires: float
    flow: int = 0
    used: bool = False


@dataclass
class Link:
    student_id: Optional[int]  # None while registering: the account comes later
    owner: str
    expires: float
    nim: str = ""
    name: str = ""
    done: bool = False
    credential: Optional[Dict[str, Any]] = None  # pending registration only


class PhoneLogin:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._current: Optional[str] = None
        self._station: Dict[str, _Station] = {}
        self._links: Dict[str, Link] = {}
        self._challenges: Dict[Tuple[str, str], Tuple[bytes, float]] = {}

    # ---- station QR ----

    def station_token(self, flow: int = 0) -> Tuple[str, float]:
        """The token the station shows now and its seconds left; a new one once
        the current token expired, was used or is of an earlier QR screen."""
        with self._lock:
            now = self._clock()
            self._prune(now)
            cur = self._station.get(self._current or "")
            if cur is None or cur.used or now >= cur.expires or cur.flow != flow:
                self._current = secrets.token_urlsafe(18)
                cur = self._station[self._current] = _Station(
                    now + STATION_SECONDS, flow
                )
            return self._current, cur.expires - now

    def station_flow(self, token: str) -> Optional[int]:
        """The QR screen (Station.qr_flow) this token was shown on."""
        with self._lock:
            entry = self._station.get(token)
            return entry.flow if entry is not None else None

    def station_status(self, token: str) -> str:
        """'valid' (unused, in time), 'expired' (known but rotated or used) or
        'unknown'."""
        with self._lock:
            now = self._clock()
            self._prune(now)
            entry = self._station.get(token)
            if entry is None:
                return "unknown"
            return "valid" if not entry.used and now < entry.expires else "expired"

    def consume_station(self, token: str) -> bool:
        """Use the token once. Its 30 s are not checked again here: a pending
        challenge (issued while it was valid) is what allows a late verify."""
        with self._lock:
            entry = self._station.get(token)
            if entry is None or entry.used:
                return False
            entry.used = True
            return True

    # ---- admin phone link ----

    def start_link(
        self, student_id: Optional[int], owner: str, nim: str = "", name: str = ""
    ) -> Tuple[str, float]:
        with self._lock:
            now = self._clock()
            self._prune(now)
            token = secrets.token_urlsafe(18)
            sid = None if student_id is None else int(student_id)
            self._links[token] = Link(sid, owner, now + LINK_SECONDS, nim, name)
            return token, LINK_SECONDS

    def link(self, token: str) -> Optional[Link]:
        """The pending link for this token, None once done or expired."""
        with self._lock:
            entry = self._links.get(token)
            if entry is None or entry.done or self._clock() >= entry.expires:
                return None
            return entry

    def finish_link(self, token: str, credential=None) -> bool:
        """Mark the link done; a registration link keeps the credential."""
        with self._lock:
            entry = self._links.get(token)
            if entry is None or entry.done:
                return False
            entry.done = True
            entry.credential = credential
            return True

    def pending_credential(self, token: str, owner: str) -> Optional[Link]:
        """The finished registration link of this admin browser, None if
        missing, not done, or already taken. Kept PENDING_SECONDS after the
        link expired, so the form can still be submitted later."""
        with self._lock:
            entry = self._links.get(token)
            if entry is None or entry.owner != owner or entry.credential is None:
                return None
            return entry

    def take_credential(self, token: str) -> None:
        with self._lock:
            entry = self._links.get(token)
            if entry is not None:
                entry.credential = None

    def link_status(self, token: str, owner: str) -> str:
        with self._lock:
            entry = self._links.get(token)
            if entry is None or entry.owner != owner:
                return "expired"
            if entry.done:
                return "done"
            return "pending" if self._clock() < entry.expires else "expired"

    # ---- WebAuthn challenges, one per (kind, token) ----

    def put_challenge(self, kind: str, token: str, challenge: bytes) -> None:
        with self._lock:
            self._challenges[(kind, token)] = (
                challenge,
                self._clock() + CHALLENGE_SECONDS,
            )

    def take_challenge(self, kind: str, token: str) -> Optional[bytes]:
        """The pending challenge (once), None if missing or too old."""
        with self._lock:
            entry = self._challenges.pop((kind, token), None)
            if entry is None or self._clock() >= entry[1]:
                return None
            return entry[0]

    def _prune(self, now: float) -> None:
        for token, s in list(self._station.items()):
            if now - s.expires > RECENT_SECONDS:
                del self._station[token]
        for token, link in list(self._links.items()):
            keep = PENDING_SECONDS if link.credential is not None else RECENT_SECONDS
            if now - link.expires > keep:
                del self._links[token]
        for key, (_, until) in list(self._challenges.items()):
            if now >= until:
                del self._challenges[key]
