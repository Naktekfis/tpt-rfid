"""
Glue between the reader's inventory rounds, the presence monitor and the DB.

Known tags (Tool.rfid_uid) get their presence stored; an unborrowed tool that
stays out of the reader field for `alarm_confirm_seconds` raises an AlarmEvent
and a reader beep. Unknown tags in the field are kept in memory for tool
registration.

With `background=True` the reader thread only updates the monitor; DB, station
and alarm work runs on one worker thread so slow handling never delays the next
inventory round.
"""

from __future__ import annotations

import json
import logging
import math
import os
import queue
import threading
import time
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional, Set

from sqlalchemy.exc import SQLAlchemyError

from .presence import READER_STALL_AFTER, PresenceEvent, PresenceMonitor
from .rack_activity import WINDOW_BEFORE
from .rfid_diagnostics import LossDiagnostics

logger = logging.getLogger(__name__)

LAST_SEEN_WRITE_INTERVAL = 10.0  # s between last_seen_at writes per tool
WORKER_IDLE_CHECK = 0.5  # s; pending alarms still fire if rounds stop
# READER_STALL_AFTER (from presence): no inventory round of any reader for
# this long means presence is unknown until reading resumes (judged afresh).
PROFILE_SAVE_INTERVAL = 60.0  # s between writes of the learned miss bursts
PROFILE_VERSION = 2
# Rounds waiting for the worker. ~25 s of two readers at ~20 rounds/s: a full
# queue means the worker is stuck, so a round is dropped (counted, logged)
# after blocking the reader thread at most INGRESS_PUT_TIMEOUT.
INGRESS_QUEUE_SIZE = 512
INGRESS_PUT_TIMEOUT = 1.0
PRUNE_INTERVAL = 3600.0
PRUNE_AGE = 24 * 3600.0  # unregistered, absent tags older than this are forgotten
# Rounds waiting this long (s) with no item handled: the worker is stuck.
WORKER_STUCK_AFTER = 5.0
ALARM_RETRY_SECONDS = 1.0  # a departure whose DB write failed is tried again
SETTLE_SECONDS = 2.0  # longest a tap or button waits for the worker's backlog


class ToolPresenceService:
    def __init__(
        self,
        app,
        database,
        reader,
        monitor: PresenceMonitor,
        alarm_enabled: bool = True,
        clock: Callable[[], float] = time.monotonic,
        station=None,
        alarm_observer=None,
        alarm_confirm_seconds: float = 0.0,
        background: bool = False,
        experiment=None,
        profile_path: Optional[str] = None,
        shadow=None,
        shadow_acts: bool = False,
        gate=None,
        boot_grace: float = 15.0,
        fade_max: float = 1800.0,
    ):
        self.app = app
        self.database = database
        self.reader = reader
        self.monitor = monitor
        # Optional AdaptivePresence fed the same rounds; its events are only
        # counted (legacy vs shadow), never acted on.
        self.shadow = shadow
        # RFID_PRESENCE_ENGINE=v2: the adaptive engine's events are acted on
        # and the legacy ones are only counted (roles swapped).
        self.shadow_acts = shadow_acts and shadow is not None
        self._compare: Dict[str, int] = {}
        self.alarm_enabled = alarm_enabled
        self._clock = clock
        self.station = station  # optional Station: gets first look at tool events
        self.alarm_observer = alarm_observer
        # Optional ExperimentMode: while active, rounds are ignored entirely.
        self.experiment = experiment
        self._paused = False
        self._lock = threading.Lock()
        self._save_lock = threading.Lock()
        self._unknown: Set[str] = set()
        self._known: Dict[str, int] = {}  # epc -> tool id
        # epc -> clock time its unit was registered in this run: a "left"
        # decided before that belongs to the unit that had the tag earlier.
        self._registered: Dict[str, float] = {}
        self._last_write: Dict[str, float] = {}
        self._diagnostics = LossDiagnostics()
        # A missing unborrowed tool waits here (epc -> (due, event)) so a short
        # read gap at the edge of the field does not become a false alarm.
        self.alarm_confirm_seconds = alarm_confirm_seconds
        # The tool id tells a unit re-registered on the same tag apart.
        self._pending: Dict[str, tuple] = {}  # epc -> (due, event, tool id)
        # Returns whose DB write failed (epc -> (due, event)): tried again, and
        # stored before anything else happens to that tool.
        self._returns: Dict[str, tuple] = {}
        # Optional RackGate (utils/rack_activity.py): the camera's verdict on
        # an unborrowed tool's "left". Quiet records wait here (epc -> (event,
        # record)) for the tool back, activity, or the hold deadline.
        self.gate = gate
        self._held: Dict[str, tuple] = {}
        self._last_read: Dict[str, float] = {}  # epc -> last round with it
        self._next_prune = 0.0
        # Rounds of all readers update the monitor and enter the queue under
        # one lock, so the worker sees events in the order they were decided.
        self._ingest_lock = threading.Lock()
        self._children = list(getattr(reader, "readers", None) or [reader])
        # Presence in the DB is from the previous run: start every unit as
        # "unknown"; once every reader has run for `boot_grace`, units still
        # not seen become "missing" (no alarm: nobody knows when they left).
        self.boot_grace = boot_grace
        self.fade_max = fade_max  # a faded hold shows "missing" after this (s)
        with app.app_context():
            database.reset_tool_presence()
        self._boot_first: Dict[int, float] = {}  # reader -> first round since start
        self._boot_sweep_done = False
        self._last_round_at: Optional[float] = None
        self._queue: Optional[queue.Queue] = None
        self._unhandled = 0  # queued items with events, guarded by _settled
        self._settled = threading.Condition()
        self._progress_at = (
            clock()
        )  # worker: last item handled (progress, not liveness)
        if background:
            self._queue = queue.Queue(INGRESS_QUEUE_SIZE)
            threading.Thread(
                target=self._work,
                args=(self._queue,),
                name="tool-presence",
                daemon=True,
            ).start()
        # Learned per-tag miss bursts survive restarts in a small JSON file.
        self.profile_path = profile_path
        self._saved_profiles: Dict = {}
        self._next_profile_save = 0.0
        # RF config fingerprints of the readers the profiles were learned
        # with (None: unknown/legacy file, adopted once the readers report).
        self._rf_context: Optional[List[str]] = None
        self._load_profiles()
        # One listener per physical reader, so presence knows which reader
        # ran each round (a MultiReader exposes its readers as `.readers`).
        for index, child in enumerate(self._children):
            child.add_round_listener(
                lambda epcs, index=index: self.on_round(epcs, index)
            )

    def _experiment_active(self) -> bool:
        return self.experiment is not None and self.experiment.is_active()

    def _load_profiles(self) -> None:
        if not self.profile_path:
            return
        # A damaged or missing file (crash between the two renames in
        # _save_profiles) falls back to the previous checkpoint, then to none.
        for path in (self.profile_path, self.profile_path + ".bak"):
            try:
                with open(path) as handle:
                    data = json.load(handle)
                break
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                logger.exception("Presence: cannot read %s", path)
        else:
            return
        # v1: a bare {epc: [gaps]} map, context unknown; v2 adds rf_context.
        if isinstance(data, dict) and data.get("version") == PROFILE_VERSION:
            context = data.get("rf_context")
            if isinstance(context, list) and all(isinstance(c, str) for c in context):
                self._rf_context = context
            if self.shadow is not None:
                self.shadow.load_profiles(data.get("adaptive"))
            data = data.get("bursts")
        self.monitor.load_profiles(data)
        self._saved_profiles = self._profiles(False)

    def _profiles(self, decay: bool = True) -> Dict:
        return {
            "bursts": self.monitor.profiles(decay),
            "adaptive": self.shadow.profiles() if self.shadow is not None else None,
        }

    def _check_rf_context(self) -> None:
        """Learned gaps belong to the RF config they were learned with: when a
        reader comes back with another band/power/firmware, start over."""
        current = [getattr(c, "_rf_fingerprint", None) for c in self._children]
        if None in current or current == self._rf_context:
            return
        if self._rf_context is not None:
            logger.warning(
                "Presence: reader RF config changed (%s -> %s); learned gaps reset",
                self._rf_context,
                current,
            )
            self.monitor.clear_profiles()
            if self.shadow is not None:
                self.shadow.clear_profiles()
        self._rf_context = current

    def _save_profiles(self, now: float) -> None:
        with self._save_lock:
            self._save_profiles_locked(now)

    def _save_profiles_locked(self, now: float) -> None:
        if not self.profile_path or now < self._next_profile_save:
            return
        self._next_profile_save = now + PROFILE_SAVE_INTERVAL
        stable = self._profiles(False)  # decayed values change every call
        if stable == self._saved_profiles:
            return
        profiles = self._profiles()
        temp = self.profile_path + ".tmp"
        data = {
            "version": PROFILE_VERSION,
            "saved_utc": datetime.utcnow().isoformat() + "Z",
            "rf_context": self._rf_context,
            **profiles,
        }
        try:
            with open(temp, "w") as handle:
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())
            if os.path.exists(self.profile_path):
                os.replace(self.profile_path, self.profile_path + ".bak")
            os.replace(temp, self.profile_path)
        except OSError:
            # Retried at the next interval; learning goes on in memory.
            self._diagnostics.increment("profile_save_failures_total")
            logger.exception("Presence: cannot write %s", self.profile_path)
            return
        self._saved_profiles = stable

    def on_round(self, epcs: Iterable[str], source: int = 0) -> None:
        if self._experiment_active():
            with self._lock:
                self._paused = True
            if self._queue is None:  # inline: drop pending alarms now
                self._process([], None, self._clock())
            return
        epcs = list(epcs)
        with self._ingest_lock:
            now = self._clock()
            with self._lock:
                resume, self._paused = self._paused, False
            if resume:
                # The monitor is stale from before the experiment: start over
                # as on boot, so tools moved meanwhile raise no alarm.
                self.monitor.reset()
                if self.shadow is not None:
                    self.shadow.reset()
            events = self.monitor.update(epcs, source)
            if self.shadow is not None:
                self._count("legacy", events)
                # RMT01 keeps {epc: dBm} of the round it just emitted (same thread)
                child = self._children[source] if source < len(self._children) else None
                adaptive = self.shadow.update(
                    epcs, source, rssi=getattr(child, "last_round_rssi", None)
                )
                self._count("shadow", adaptive)
                if self.shadow_acts:
                    events = adaptive
            item = (events, epcs, now, resume, source)
            work = self._queue
            if work is None:
                self._process(*item)
                return
            if events:
                self._track(1)
            try:
                work.put(item, timeout=INGRESS_PUT_TIMEOUT)
            except queue.Full:
                # Never silent. An event-less round only delays decisions
                # (departures need later rounds, a hit is re-read), but events
                # are edge-triggered and never re-emitted: wait for room.
                self._diagnostics.increment("ingress_overflow_total")
                if not events:
                    logger.error("Presence: worker backlog full; round dropped")
                    return
                logger.error("Presence: worker backlog full; waiting to queue events")
                while self._queue is work:  # stop() swaps it: then give up
                    try:
                        work.put(item, timeout=INGRESS_PUT_TIMEOUT)
                        return
                    except queue.Full:
                        continue
                self._track(-1)

    def _track(self, change: int) -> None:
        with self._settled:
            self._unhandled += change
            self._settled.notify_all()

    def settle(self, timeout: Optional[float] = None) -> bool:
        """Wait until the worker handled every event decided so far; False on
        timeout. Call it without the station lock: the worker takes that."""
        with self._settled:
            return self._settled.wait_for(
                lambda: self._unhandled == 0,
                SETTLE_SECONDS if timeout is None else timeout,
            )

    def departure_pending(self) -> bool:
        """A tool left, or may have, and nobody was charged for it yet. Never
        waits, so the station may ask while it holds its lock."""
        return not self.settle(0) or bool(self._pending)

    def stop(self) -> None:
        """End the worker; later rounds are handled inline on the caller."""
        work, self._queue = self._queue, None
        if work is not None:
            work.put(None)
        self._next_profile_save = 0.0
        self._save_profiles(self._clock())

    def _work(self, work: queue.Queue) -> None:
        while True:
            # Wake for the next pending alarm, not only every idle check.
            due = min(
                [pending[0] for pending in list(self._pending.values())]
                + [entry[0] for entry in list(self._returns.values())]
                + [
                    r["due"] for _, r in list(self._held.values()) if not r.get("faded")
                ],
                default=None,
            )
            timeout = WORKER_IDLE_CHECK
            if due is not None:
                timeout = min(timeout, max(0.0, due - self._clock()))
            try:
                item = work.get(timeout=timeout)
            except queue.Empty:
                item = ([], None, self._clock())
            if item is None:
                return
            if item[1] is not None:
                self._diagnostics.record("ingress_age", self._clock() - item[2])
            try:
                self._process(*item)
            except Exception:  # worker boundary: keep monitoring after a bad round
                logger.exception("Tool presence handling failed")
            finally:
                if item[0]:
                    self._track(-1)
            self._progress_at = self._clock()

    def _process(
        self,
        events: List[PresenceEvent],
        epcs,
        now: float,
        resume: bool = False,
        source: int = 0,
    ) -> None:
        if self._experiment_active():
            self._pending.clear()
            self._returns.clear()
            self._drop_holds(now)
            return
        with self.app.app_context():
            if resume:
                logger.info("Presence: experiment mode ended; units set to unknown")
                self._restart()
            for event in events:
                self._diagnostics.increment("presence_events_total")
                self._diagnostics.record(
                    "event_to_handler", max(0.0, self._clock() - event.at)
                )
                if event.kind == "left":
                    self._diagnostics.increment("missing_events_total")
                started = self._clock()
                try:
                    self._handle_guarded(event, now)
                finally:
                    self._diagnostics.record("event_handler", self._clock() - started)
            self._fire_due_alarms(self._clock())
            self._check_holds(self._clock())
            self._check_rf_context()
            self._save_profiles(now)
            self._prune(now)
            if epcs is not None:
                for epc in epcs:
                    self._last_read[epc] = now
                self._last_round_at = now
                self._touch_last_seen(epcs, now)
                self._boot_sweep(now, source)
            else:
                self._check_stall(now)

    def _prune(self, now: float) -> None:
        """Hourly: forget foreign tags read once and unseen for a day (they
        would be looped over every round and saved in the profiles forever).
        Registered tools (`_known`) are never pruned."""
        if now < self._next_prune:
            return
        self._next_prune = now + PRUNE_INTERVAL
        with self._lock:
            keep = set(self._known)
        for epc in [e for e, at in self._last_read.items() if now - at > PRUNE_AGE]:
            if epc not in keep:
                del self._last_read[epc]
        self.monitor.prune(keep, PRUNE_AGE)
        if self.shadow is not None:
            self.shadow.prune(keep, PRUNE_AGE)

    def _handle_guarded(self, event: PresenceEvent, now: float) -> None:
        """Events are never re-emitted: retry once, then count. A departure or
        a return stays queued: losing it would lose the alarm, or keep the loan
        open."""
        from .models import db

        try:
            self._handle(event, now)
            return
        except Exception as exc:  # e.g. sqlite "database is locked"
            logger.warning("Presence event %s failed, retrying: %s", event.kind, exc)
            db.session.rollback()
        time.sleep(0.2)
        try:
            self._handle(event, now)
        except Exception:
            logger.exception("Presence event %s failed twice", event.kind)
            db.session.rollback()
            self._diagnostics.increment("event_handler_errors_total")
            if event.kind == "left":
                if event.epc in self._known or event.epc in self._returns:
                    self._retry_later(
                        event, self._known.get(event.epc), self._clock()
                    )
            elif event.kind in ("new", "back"):
                self._returns[event.epc] = (self._clock() + ALARM_RETRY_SECONDS, event)

    def _retry_later(
        self, event: PresenceEvent, tool_id: Optional[int], now: float
    ) -> None:
        self._pending[event.epc] = (now + ALARM_RETRY_SECONDS, event, tool_id)

    def _check_stall(self, now: float) -> None:
        if (
            self._last_round_at is None
            or now - self._last_round_at <= READER_STALL_AFTER
        ):
            return
        self._last_round_at = None
        logger.warning(
            "Presence: no reader round for %.0f s; units set to unknown",
            READER_STALL_AFTER,
        )
        with self._ingest_lock:
            self.monitor.reset()
            if self.shadow is not None:
                self.shadow.reset()
        self._restart()

    def _restart(self) -> None:
        """Forget runtime state and judge presence afresh, as on start."""
        self._last_round_at = None
        with self._lock:
            self._unknown.clear()
            self._known.clear()
            self._last_write.clear()
        self._pending.clear()
        self._drop_holds(self._clock())
        self._boot_first.clear()
        self._boot_sweep_done = False
        self.database.reset_tool_presence()

    def _boot_sweep(self, now: float, source: int = 0) -> None:
        """Units unseen once every reader has inventoried for `boot_grace`
        become missing (no alarm). One silent reader keeps them unknown: the
        rack has not been fully checked. If the camera saw nobody at the rack
        meanwhile, unseen available units return on one read."""
        if self._boot_sweep_done:
            return
        self._boot_first.setdefault(source, now)
        if len(self._boot_first) < len(self._children) or any(
            now - at <= self.boot_grace for at in self._boot_first.values()
        ):
            return
        self._boot_sweep_done = True
        if self._camera_quiet(min(self._boot_first.values()), now):
            for epc in self.database.unseen_available_tags():
                self._set_quiet(epc, True)
        count = self.database.reset_tool_presence("unknown", "missing")
        if count:
            logger.info(
                "Presence: %d unit(s) not seen since start marked missing", count
            )

    def _handle(self, event: PresenceEvent, now: float) -> None:
        epc = event.epc
        if event.kind == "lost":
            # Its reader stopped while others read on: unknown, no alarm.
            self._pending.pop(epc, None)
            self._drop_holds(now, [epc])
            with self._lock:
                self._unknown.discard(epc)
                self._last_write.pop(epc, None)
                tool_id = self._known.pop(epc, None)
            if tool_id is not None:
                logger.warning("Presence: reader of tool %s stopped; unknown", tool_id)
                self.database.set_tool_presence(tool_id, "unknown")
            return
        if event.kind in ("new", "back"):
            if self._pending.pop(epc, None) is not None:
                self._diagnostics.increment("alarms_cancelled_total")
            held = self._held.pop(epc, None)
            if held is not None:
                self._set_quiet(epc, False)
                self.gate.finish(held[1], "back", now)
            self._arrived(event, now, self_test=held is None)
            return

        # "left"
        if epc in self._returns:  # the earlier loan ends first
            self._arrived(self._returns[epc][1], now)
        with self._lock:
            self._unknown.discard(epc)
            self._last_write.pop(epc, None)
            tool_id = self._known.get(epc)
        if tool_id is None:
            return
        info = self.database.get_tool_presence_info(epc)
        if info is None:
            return
        if info["id"] != tool_id or self._before_registration(event):
            # The unit that left is gone; nobody read the tag for the new one.
            self.database.set_tool_presence(info["id"], "unknown")
            return
        # Borrowed tools are meant to leave; in a session the station borrows it.
        available = info["status"] == "available"
        info["left_at"] = event.at
        alarm = available and not self._station_handled("on_tool_left", info)
        if available and not alarm:
            self._gate_self_test(epc, now)  # a borrow in a session: a real take
        if alarm and self.alarm_confirm_seconds > 0:
            # Stay "present" on the board until the alarm is confirmed, so the
            # tile turns red together with the alarm, not before it.
            due = event.at + self.alarm_confirm_seconds
            self._pending[epc] = (due, event, info["id"])
            return
        if alarm and self._gate_holds(epc, info, event, now):
            return
        self.database.set_tool_presence(info["id"], "missing")
        if alarm:
            self._raise_alarm(info, event)

    def _arrived(
        self, event: PresenceEvent, now: float, self_test: bool = False
    ) -> None:
        """Store that the tool is on the rack. Safe to repeat after a failed
        write."""
        epc = event.epc
        info = self.database.get_tool_presence_info(epc)
        if info is None:
            with self._lock:
                self._unknown.add(epc)
        else:
            if self_test and event.kind == "back" and self._in_session():
                self._gate_self_test(epc, now)  # a return in a session: a real hand
            with self._lock:
                self._unknown.discard(epc)
                self._known[epc] = info["id"]
                self._last_write[epc] = now
            # "new" counts too: a borrowed tool already in the field at boot
            # came back while the app was down. Returns need no session and
            # close at once, also a tool put back while still choosing. The
            # loan is looked up in there: a tap may have made one since `info`.
            if self.database.close_borrow(info["id"]) is not None:
                self._station_handled("on_tool_returned", info)
        self._returns.pop(epc, None)

    def _fire_due_alarms(self, now: float) -> None:
        from .models import db

        for epc, (due, event) in list(self._returns.items()):
            if now < due:
                continue
            try:
                self._arrived(event, now)
            except Exception as exc:  # e.g. sqlite "database is locked"
                logger.warning("Presence: return not stored, will retry: %s", exc)
                db.session.rollback()
                self._returns[epc] = (now + ALARM_RETRY_SECONDS, event)
        for due, event, tool_id in list(self._pending.values()):
            if now < due:
                continue
            if event.epc in self._returns:  # not before the return is stored
                self._retry_later(event, tool_id, now)
                continue
            try:
                self._confirm_departure(event, tool_id, now)
            except Exception as exc:  # e.g. sqlite "database is locked"
                self._departure_failed(event, tool_id, now, exc)
            else:
                del self._pending[event.epc]

    def _departure_failed(
        self, event: PresenceEvent, tool_id: int, now: float, exc: Exception
    ) -> None:
        from .models import db

        logger.warning("Presence: departure not stored, will retry: %s", exc)
        db.session.rollback()
        self._diagnostics.increment("departure_retries_total")
        self._retry_later(event, tool_id, now)

    def _confirm_departure(
        self, event: PresenceEvent, tool_id: int, now: float
    ) -> None:
        """The tool stayed away. Safe to repeat after a failed write."""
        info = self.database.get_tool_presence_info(event.epc)
        if (
            info is None
            or (tool_id is not None and info["id"] != tool_id)
            or self._before_registration(event)
        ):
            return  # unit deleted; a new unit on this tag never left
        info["left_at"] = event.at
        # A session may have started while we waited: it borrows the tool.
        alarm = info["status"] == "available" and not self._station_handled(
            "on_tool_left", info
        )
        if alarm and self._gate_holds(event.epc, info, event, now):
            return
        self.database.set_tool_presence(info["id"], "missing")
        if alarm:
            self._raise_alarm(info, event)

    def _before_registration(self, event: PresenceEvent) -> bool:
        with self._lock:
            return event.at <= self._registered.get(event.epc, -math.inf)

    def _gate_holds(
        self, epc: str, info: Dict, event: PresenceEvent, now: float
    ) -> bool:
        """Ask the camera before an alarm. True: enforce mode saw nobody at
        the rack, so the alarm waits (tile stays present) in _held."""
        if self.gate is None or self.gate.mode == "off":
            return False
        last_seen = self._last_read.get(epc, event.at)
        try:
            verdict, record = self.gate.decide(info["id"], epc, last_seen, now)
        except Exception:  # the gate must never cost an alarm
            logger.exception("Rack gate decision failed; alarm goes ahead")
            return False
        if verdict != "quiet":
            return False
        self._held[epc] = (event, record)
        if self.gate.enforce:
            self._set_quiet(epc, True)  # one read brings it back
        return self.gate.enforce

    def _check_holds(self, now: float) -> None:
        """Resolve held "left"s ("back" is in _handle). Enforce: activity, or
        camera "unknown" that lasts, raises the alarm; a session borrows the
        tool; past the deadline a quiet hold greys the unit (presence
        "unknown", no alarm) and goes on. Shadow: logged as before."""
        for epc, (event, record) in list(self._held.items()):
            if record["mode"] != "enforce":  # shadow: the alarm already went off
                verdict = (
                    "quiet" if now >= record["due"] else self.gate.check(record, now)
                )
                if verdict == "quiet" and now < record["due"]:
                    continue
                del self._held[epc]
                self.gate.finish(
                    record, "timeout" if verdict == "quiet" else verdict, now
                )
                continue
            started = self._session_started()
            if started is not None and record["last_seen"] < started - WINDOW_BEFORE:
                continue  # faded before this session: never the student's borrow
            if record.get("faded") and now - record["last_seen"] > self.fade_max:
                if not record.get("fade_expired"):  # long gone: shown missing, no alarm
                    record["fade_expired"] = True
                    info = self.database.get_tool_presence_info(epc)
                    if info is not None:
                        self.database.set_tool_presence(info["id"], "missing")
            verdict = self.gate.check_since(record, now)
            if verdict == "quiet" and started is None:
                if now >= record["due"] and not record.get("faded"):
                    self._fade(epc, record, now)
                continue
            del self._held[epc]
            self._set_quiet(epc, False)
            try:
                self._end_hold(event, record, verdict, now)
            except Exception as exc:  # e.g. sqlite "database is locked"
                self._departure_failed(event, record["tool_id"], now, exc)

    def _end_hold(
        self, event: PresenceEvent, record: Dict, verdict: str, now: float
    ) -> None:
        info = self.database.get_tool_presence_info(event.epc)
        if info is None or info["id"] != record["tool_id"]:
            return  # unit deleted; a new unit on this tag never left
        info["left_at"] = event.at
        self.database.set_tool_presence(info["id"], "missing")
        if info["status"] != "available":
            self.gate.finish(record, "not_available", now)
        elif self._station_handled("on_tool_left", info):
            self.gate.finish(record, "session_borrow", now)
        else:
            self.gate.finish(record, "timeout" if verdict == "quiet" else verdict, now)
            self._raise_alarm(info, event)

    def _fade(self, epc: str, record: Dict, now: float) -> None:
        """Quiet past the hold: most likely an RF fade with the unit on the
        rack. Shown as "unknown" (belum terbaca), no alarm; still held."""
        info = self.database.get_tool_presence_info(epc)
        if info is not None and info["status"] != "available":
            del self._held[epc]
            self._set_quiet(epc, False)
            self.gate.finish(record, "not_available", now)
            return
        record["faded"] = True
        if info is not None:
            self.database.set_tool_presence(info["id"], "unknown")
        self.gate.finish(record, "faded", now)

    def _drop_holds(self, now: float, epcs: Optional[Iterable[str]] = None) -> None:
        for epc in list(self._held) if epcs is None else epcs:
            held = self._held.pop(epc, None)
            if held is not None:
                self._set_quiet(epc, False)
                self.gate.finish(held[1], "cleared", now)

    def _set_quiet(self, epc: str, on: bool) -> None:
        if self.shadow is not None:
            self.shadow.set_quiet(epc, on)

    def _camera_quiet(self, start: float, now: float) -> bool:
        """Enforce gate saw nobody at the rack over [start - WINDOW_BEFORE, now]."""
        if self.gate is None or not self.gate.enforce:
            return False
        try:
            verdict = self.gate.activity.verdict(start - WINDOW_BEFORE, now)[0]
        except Exception:  # the gate must never change presence on failure
            logger.exception("Rack gate verdict failed at the boot sweep")
            return False
        return verdict == "quiet"

    def _session_started(self) -> Optional[float]:
        started_at = getattr(self.station, "session_started_at", None)
        if started_at is not None:
            return started_at()
        return -math.inf if self._in_session() else None

    def _in_session(self) -> bool:
        in_session = getattr(self.station, "in_session", None)
        return bool(in_session and in_session())

    def _gate_self_test(self, epc: str, now: float) -> None:
        if self.gate is not None and epc in self._last_read:
            self.gate.self_test(self._last_read[epc] - WINDOW_BEFORE, now)

    def _raise_alarm(self, info: Dict, event: PresenceEvent) -> None:
        if self.database.open_alarm_for_tool(info["id"]) is not None:
            return
        alarm = self.database.create_alarm(info["id"])
        if alarm is None:
            return  # deleted or borrowed since `info`
        alarm_committed_at = self._clock()
        self._diagnostics.record(
            "missing_to_alarm_commit", max(0.0, alarm_committed_at - event.at)
        )
        logger.warning(f"ALARM: tool {info['id']} left the reader field")
        # Beep first: evidence capture may touch the disk and must not delay it.
        if self.alarm_enabled:
            self.reader.beep()
            enqueued_at = self._clock()
            self._diagnostics.record(
                "alarm_commit_to_beep_enqueue",
                max(0.0, enqueued_at - alarm_committed_at),
            )
            self._diagnostics.record(
                "missing_to_beep_enqueue", max(0.0, enqueued_at - event.at)
            )
            self._diagnostics.increment("alarm_beeps_enqueued_total")
        if self.alarm_observer is not None:
            try:
                self.alarm_observer(alarm)
            except Exception:  # background callback boundary: alarm/beep are done
                logger.exception("Alarm evidence capture failed")

    def _station_handled(self, method: str, info: Dict) -> bool:
        if self.station is None:
            return False
        try:
            return bool(getattr(self.station, method)(info))
        except SQLAlchemyError:
            raise  # not an answer: the worker rolls back and tries again
        except Exception:  # reader-thread boundary: fall back to the no-session path
            logger.exception("Station %s failed", method)
            return False

    def _touch_last_seen(self, epcs: List[str], now: float) -> None:
        """Refresh last_seen_at of tools that are present. A tool that left
        has no _last_write entry until its "back"/"new" event: one stray read
        of it must not write "present" past the return confirmation."""
        with self._lock:
            due = [
                (epc, tool_id)
                for epc, tool_id in self._known.items()
                if epc in epcs
                and epc in self._last_write
                and now - self._last_write[epc] >= LAST_SEEN_WRITE_INTERVAL
            ]
            for epc, _ in due:
                self._last_write[epc] = now
        for _, tool_id in due:
            self.database.set_tool_presence(tool_id, "present", datetime.utcnow())

    def tool_registered(self, epc: str, tool_id: int) -> None:
        """A unit was just created for this EPC (admin, in a request). If the
        tag is in the field as "unknown", the monitor will not report it again,
        so take it over here: known, present now, not listed as unknown. A tag
        that already left keeps the new unit unread until its next read."""
        engine = self.shadow if self.shadow_acts else self.monitor
        with self._ingest_lock:  # no round decides between these two lines
            in_field = engine.is_present(epc)
            registered = self._clock()
        with self._lock:
            self._registered[epc] = registered
            # Also a freed tag re-registered as a new unit while in the field.
            if epc not in self._unknown and self._known.get(epc, tool_id) == tool_id:
                return
            self._unknown.discard(epc)
            self._known[epc] = tool_id
            if in_field:
                self._last_write[epc] = self._clock()
        if in_field:
            self.database.set_tool_presence(tool_id, "present", datetime.utcnow())

    def unknown_epcs(self) -> List[str]:
        with self._lock:
            return sorted(self._unknown)

    def open_alarms(self) -> List[Dict]:
        with self.app.app_context():
            return self.database.get_open_alarms()

    def _count(self, engine: str, events: List[PresenceEvent]) -> None:
        for event in events:
            key = "{}_{}_total".format(engine, event.kind)
            self._compare[key] = self._compare.get(key, 0) + 1

    def diagnostics(self) -> dict:
        result = self._diagnostics.snapshot()
        work = self._queue
        if work is not None:
            age = self._clock() - self._progress_at
            result["worker"] = {
                "queue_depth": work.qsize(),
                "last_progress_age_s": round(age, 3),
                "stuck": work.qsize() > 0 and age > WORKER_STUCK_AFTER,
            }
        if self.shadow is not None:
            with self._ingest_lock:  # _compare is written under it
                compare = dict(self._compare)
            result["shadow"] = {**self.shadow.diagnostics(), **compare}
        if self.gate is not None and self.gate.mode != "off":
            result["rack_gate"] = dict(self.gate.diagnostics(), held=len(self._held))
        return result
