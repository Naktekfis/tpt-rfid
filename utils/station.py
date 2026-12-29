"""NFC station sessions tied to UHF tool-presence events.

A KTM tap or a phone passkey (station QR) opens a borrowing session; returns
need no session (a rack read closes the loan). Timeouts are evaluated
lazily by every public method, including the state API's regular polling.
A lock serializes NFC callbacks, UHF events, and request threads.

Lock order: this lock, then SQLite's write lock. Never take this lock with a
write transaction open, and never wait for the rack worker (`settle`) while
holding it: the worker needs it to finish.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from .helpers import utc_to_wib

logger = logging.getLogger(__name__)

UNKNOWN_CARD_SECONDS = 4.0
SUMMARY_SECONDS = 3.0
QR_LOGIN_SECONDS = 60.0  # station QR left untouched goes back Home
QR_NOTICE_SECONDS = 4.0  # qr_expired / phone_unlinked, then the QR again
QR_STATES = ("qr_login", "qr_expired", "phone_unlinked")


class Station:
    def __init__(
        self,
        app,
        database,
        clock: Callable[[], float] = time.monotonic,
        session_seconds: float = 60.0,
        extend_seconds: float = 30.0,
        max_seconds: float = 120.0,
        alarm_grace_seconds: float = 60.0,
        experiment=None,
    ):
        self.app = app
        self.database = database
        self._clock = clock
        self.session_seconds = session_seconds
        self.extend_seconds = extend_seconds
        self.max_seconds = max_seconds
        self.alarm_grace_seconds = alarm_grace_seconds
        self.experiment = experiment  # optional ExperimentMode: no new sessions
        self._lock = threading.RLock()
        # Waits (bounded) until the rack worker handled every event decided so
        # far; False on timeout. app.py sets ToolPresenceService.settle.
        self.settle: Callable[[], bool] = lambda: True
        # True while a take is still undecided (also between retries); must not
        # wait. app.py sets ToolPresenceService.departure_pending.
        self.departure_pending: Callable[[], bool] = lambda: False
        # Ended sessions, for takes decided in them but handled later.
        self._closed: deque = deque(maxlen=8)
        self._qr_flow = 0  # one number per opening of the QR screen
        self._reset_all()

    # ---- state helpers (call with the lock held) ----

    def _reset_all(self) -> None:
        self._state = "idle"
        self._reason: Optional[str] = None
        self._student: Optional[Dict[str, Any]] = None
        self._until = 0.0  # unknown_card / summary end
        self._expires = 0.0  # session end
        self._started = 0.0  # session start (clock)
        self._tool_events = 0
        self._borrowed: List[Dict[str, Any]] = []
        self._via = "ktm"  # how the session started: ktm | passkey

    def _to_idle(self, reason: Optional[str] = None) -> None:
        self._reset_all()
        self._reason = reason

    # ---- timeouts ----

    def tick(self) -> None:
        with self._lock:
            self._tick_locked()

    def _tick_locked(self) -> None:
        now = self._clock()
        if self._state == "session" and now >= self._expires:
            self._end_locked(self._expires)
        if self._state == "summary" and now >= self._until:
            self._to_idle()
        elif self._state in ("unknown_card", "qr_login") and now >= self._until:
            self._to_idle()
        elif self._state in ("qr_expired", "phone_unlinked") and now >= self._until:
            self._state = "qr_login"
            self._until = now + QR_LOGIN_SECONDS

    # ---- NFC identity ----

    def on_card(self, uid: str) -> str:
        """Open a session for a registered card; never replace an active user.

        The reader supplies a normalized UID and suppresses held-card repeats.
        Return 'session', 'unknown_card', or 'busy' for an existing session.
        """
        self.settle()
        with self._lock:
            self._tick_locked()
            if self._state == "session":
                return "busy"
            if self._experiment_active():
                result = self._unknown_card_locked()
                self._reason = "experiment"
                return result
            with self.app.app_context():
                student = self.database.get_student_by_nfc(uid)
            if student is None:
                logger.info("Station: unregistered card ...%s", uid[-4:])
                return self._unknown_card_locked()
            self._start_session_locked(student)
            return "session"

    def reject_card(self, reason: Optional[str] = None) -> str:
        """Show the unknown-card screen for a tap the policy refused; reason
        "card_mismatch" tells the student to see an admin instead."""
        with self._lock:
            self._tick_locked()
            if self._state == "session":
                return "busy"
            result = self._unknown_card_locked()
            self._reason = reason
            return result

    # ---- QR login: the station shows a passkey QR (routes/phone_routes.py) ----

    def qr_open(self) -> bool:
        """Show the station QR; False while a session runs."""
        with self._lock:
            self._tick_locked()
            if self._state == "session" or self._experiment_active():
                return False
            self._reset_all()
            self._state = "qr_login"
            self._qr_flow += 1
            self._until = self._clock() + QR_LOGIN_SECONDS
            return True

    def qr_flow(self) -> Optional[int]:
        """Number of the QR screen now showing its QR, None without one."""
        with self._lock:
            self._tick_locked()
            return self._qr_flow if self._state == "qr_login" else None

    def qr_scanned(self, flow: Optional[int]) -> bool:
        """A phone scanned the QR of this flow: keep the screen up for it.
        False once that QR screen was left, also if a new one is open."""
        with self._lock:
            self._tick_locked()
            if self._state not in QR_STATES or flow != self._qr_flow:
                return False
            if self._state == "qr_login":
                self._until = self._clock() + QR_LOGIN_SECONDS
            return True

    def qr_notice(self, notice: str) -> bool:
        """Show qr_expired or phone_unlinked for a few seconds, then the QR
        again; False if the station is not in the QR flow."""
        with self._lock:
            self._tick_locked()
            if self._state not in QR_STATES:
                return False
            self._state = notice
            self._until = self._clock() + QR_NOTICE_SECONDS
            return True

    def qr_cancel(self) -> bool:
        with self._lock:
            self._tick_locked()
            if self._state not in QR_STATES:
                return False
            self._to_idle()
            return True

    def _unknown_card_locked(self) -> str:
        self._reset_all()
        self._state = "unknown_card"
        self._until = self._clock() + UNKNOWN_CARD_SECONDS
        return "unknown_card"

    # ---- session ----

    def start_session(
        self, student: Dict[str, Any], via: str = "ktm", flow: Optional[int] = None
    ) -> bool:
        """Start a session for a known student; False if one is already running,
        the account was deleted or, for a passkey, if the QR screen it scanned
        (`flow`) was left."""
        self.settle()
        with self._lock:
            self._tick_locked()
            if self._state == "session" or self._experiment_active():
                return False
            if via == "passkey" and (
                self._state not in QR_STATES or flow != self._qr_flow
            ):
                return False
            with self.app.app_context():  # `student` was read before the lock
                if self.database.get_student_by_id(student["student_id"]) is None:
                    return False
            self._start_session_locked(student)
            self._via = via
            return True

    def in_session(self) -> bool:
        with self._lock:
            self._tick_locked()
            return self._state == "session"

    def session_started_at(self) -> Optional[float]:
        """Clock time the running session started, or None outside one."""
        with self._lock:
            self._tick_locked()
            return self._started if self._state == "session" else None

    def _experiment_active(self) -> bool:
        return self.experiment is not None and self.experiment.is_active()

    def _start_session_locked(self, student: Dict[str, Any]) -> None:
        now = self._clock()
        self._reset_all()
        self._state = "session"
        self._student = student
        self._expires = now + self.session_seconds
        self._started = now
        sid = int(student["student_id"])
        try:
            with self.app.app_context():
                for txn in self.database.convert_recent_alarms_to_borrows(
                    sid, self.alarm_grace_seconds
                ):
                    self._borrowed.append(_entry(txn, late=True))
                    self._tool_events += 1  # attributed: "Bukan saya" no longer allowed
        except Exception:  # keep the session usable
            logger.exception("Station: session start bookkeeping failed")
        logger.info("Station: session started for student %s", sid)

    def _extend_locked(self, now: float) -> None:
        self._expires = min(self._expires + self.extend_seconds, now + self.max_seconds)

    def _end_locked(self, ended: float) -> None:
        self._closed.append(
            {
                "student": self._student,
                "started": self._started,
                "ended": ended,
                "borrowed": self._borrowed,  # the list the summary shows
            }
        )
        self._state = "summary"
        self._until = self._clock() + SUMMARY_SECONDS
        logger.info("Station: session ended")

    def end(self) -> bool:
        with self._lock:
            self._tick_locked()
            if self._state != "session":
                return False
            self._end_locked(self._clock())
            return True

    def delete_student(self, student_id: int) -> str:
        """DatabaseHandler.delete_student, or 'in_session' for the student of
        the running session. The lock keeps sessions and loans out meanwhile."""
        self.settle()
        with self._lock:
            self._tick_locked()
            if self._state == "session" and int(self._student["student_id"]) == int(
                student_id
            ):
                return "in_session"
            return self.database.delete_student(student_id)

    def cancel(self) -> str:
        """ "Bukan saya": 'ok' | 'no_session' | 'conflict' (tool events happened)."""
        self.settle()
        with self._lock:
            self._tick_locked()
            if self._state != "session":
                return "no_session"
            if self._tool_events or self.departure_pending():
                return "conflict"
            self._to_idle("cancelled")
            return "ok"

    # ---- tool events (reader thread) ----

    def on_tool_left(self, info: Dict[str, Any]) -> bool:
        """Borrow the tool for the session it left in: the one running at
        info["left_at"] (clock time of the decision), even if that ended
        before the worker got here; else the current one. False: no session."""
        with self._lock:
            self._tick_locked()
            if info.get("status") != "available":
                return False
            left_at = info.get("left_at")
            closed = None
            if left_at is not None:
                closed = next(
                    (s for s in self._closed if s["started"] <= left_at <= s["ended"]),
                    None,
                )
            if closed is None and self._state != "session":
                return False
            student_id = (closed["student"] if closed else self._student)["student_id"]
            try:
                with self.app.app_context():
                    txn = self.database.borrow_tool_atomic(student_id, str(info["id"]))
            except ValueError as exc:
                logger.warning("Station: borrow refused: %s", exc)
                with self.app.app_context():
                    if self.database.get_student_by_id(student_id) is not None:
                        # In a session every tool that leaves is a borrow: never alarm.
                        return True
                if closed is None:
                    self._to_idle()  # the account is gone, so is its session
                return False
            if closed is not None:
                closed["borrowed"].append(_entry(txn))
                if self._state == "summary" and self._borrowed is closed["borrowed"]:
                    self._until = self._clock() + SUMMARY_SECONDS  # time to read it
                return True
            self._borrowed.append(_entry(txn))
            self._tool_events += 1
            self._extend_locked(self._clock())
            return True

    def on_tool_returned(self, info: Dict[str, Any]) -> bool:
        """A borrowed tool is back on the rack (loan already closed). In a
        session it drops off the list: the borrower put it back while choosing."""
        with self._lock:
            self._tick_locked()
            if self._state != "session":
                return False
            kept = [b for b in self._borrowed if str(b["tool_id"]) != str(info["id"])]
            if len(kept) == len(self._borrowed):
                return False
            self._borrowed = kept
            self._extend_locked(self._clock())
            return True

    # ---- state for the API ----

    def state_dict(self) -> Dict[str, Any]:
        with self._lock:
            self._tick_locked()
            now = self._clock()
            out: Dict[str, Any] = {
                "state": self._state,
                "reason": self._reason,
                "student": self._student if self._state != "idle" else None,
                "experiment_mode": self._experiment_active(),
                "via": self._via,
            }
            if self._state == "session":
                out["expires_in"] = round(max(0.0, self._expires - now), 1)
                out["can_cancel"] = self._tool_events == 0
            if self._state in ("session", "summary"):
                out["borrowed"] = list(self._borrowed)
            if self._state == "summary":
                out["summary_ends_in"] = round(max(0.0, self._until - now), 1)
            elif self._state == "unknown_card":
                out["unknown_ends_in"] = round(max(0.0, self._until - now), 1)
            elif self._state == "qr_login":
                out["qr_ends_in"] = round(max(0.0, self._until - now), 1)
            elif self._state in ("qr_expired", "phone_unlinked"):
                out["notice_ends_in"] = round(max(0.0, self._until - now), 1)
            return out


def _entry(txn: Dict[str, Any], late: bool = False) -> Dict[str, Any]:
    due = txn.get("due_at")
    entry = {
        "transaction_id": txn["transaction_id"],
        "tool_id": txn["tool_id"],
        "tool_name": txn["tool_name"],
        "due_at": due.isoformat() if due is not None else None,
        "at": utc_to_wib(datetime.utcnow()).isoformat(),
    }
    if late:
        entry["late_identify"] = True
    return entry
