"""
Tool presence from repeated inventory rounds.

Pure logic, no hardware or database: feed it the EPCs seen in each round and
it reports tags that left the reader field, came back, or appeared for the
first time since start. The consumer decides what an EPC means.

Adapted from SMURF/WSTD-style RFID cleaning (see the "RFID Adaptive Presence
Engine" note): a round says "seen" or "not seen" only for the reader that ran
it, a tag leaves only when every reader that covers it has had a round past
the tag's own deadline, the deadline grows with the tag's observed miss bursts
(up to a ceiling), and a missing tag must be read twice within a second to
count as back.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from .rfid_diagnostics import SAMPLE_LIMIT, timing_summary

PRESENT = "present"
MISSING = "missing"

# A gap between two reads of a tag at least this long (s) is a miss burst
# worth learning.
BURST_MIN = 0.5
BURST_FACTOR = 1.5  # deadline = factor x longest recent burst
# The longest burst is held and halves every BURST_HALF_LIFE s. A count of
# newest bursts was forgotten in ~13 s: with two readers taking turns a tag is
# read every ~0.65 s, so every ordinary gap was a "burst" and pushed out the
# rare 5-9 s fades that caused the false alarms (2026-12-10 log).
BURST_HALF_LIFE = 3600.0
# A missing tag counts as back once read again within RETURN_WINDOW s of an
# earlier read, so one stray read of a carried tool does not end its absence.
# Time, not rounds: rounds of a reader that cannot see the tag (and the round
# rate) say nothing about it, and a weak tag is read in few rounds.
RETURN_WINDOW = 1.0
# One reader without a round this long (s) while others still read: its tags
# are "lost" (unknown), not missing. > the longest VX6336 round (25.5 s).
READER_STALL_AFTER = 30.0


@dataclass(frozen=True)
class PresenceEvent:
    kind: str  # "left" | "back" | "new" | "lost"
    epc: str
    at: float  # monitor clock time


class PresenceMonitor:
    """
    Track per-EPC presence. An EPC is MISSING once it has not been seen for
    longer than its deadline: `missing_after`, raised per tag by its learned
    miss bursts up to `max_missing_after` (default: no learning). An EPC never
    seen since start has no state, so nothing is reported as "left" on boot.
    """

    def __init__(
        self,
        missing_after: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
        max_missing_after: Optional[float] = None,
        reader_stall_after: float = READER_STALL_AFTER,
    ):
        self.missing_after = missing_after
        self.max_missing_after = max(missing_after, max_missing_after or 0.0)
        self.reader_stall_after = reader_stall_after
        self._clock = clock
        self._lock = threading.Lock()
        self._last_seen: Dict[str, float] = {}
        self._state: Dict[str, str] = {}
        self._covered: Dict[str, Set[int]] = {}  # epc -> readers that read it
        self._reader_round: Dict[int, float] = {}  # reader -> last round time
        self._returning: Dict[str, float] = {}  # missing epc -> time of its last read
        self._bursts: Dict[str, Tuple[float, float]] = {}  # epc -> (burst s, at)
        self._sighting_gaps = deque(maxlen=SAMPLE_LIMIT)
        self._departure_delays = deque(maxlen=SAMPLE_LIMIT)

    def _burst(self, epc: str) -> float:
        """Longest learned burst of `epc`, decayed to now (0 = none)."""
        held = self._bursts.get(epc)
        if held is None:
            return 0.0
        return held[0] * 0.5 ** ((self._clock() - held[1]) / BURST_HALF_LIFE)

    def _limit(self, epc: str) -> float:
        return min(
            self.max_missing_after,
            max(self.missing_after, BURST_FACTOR * self._burst(epc)),
        )

    def _unreliable(self, epc: str) -> bool:
        return (
            self.max_missing_after > self.missing_after
            and BURST_FACTOR * self._burst(epc) >= self.max_missing_after
        )

    def _learn(self, epc: str, gap: float) -> None:
        if BURST_MIN <= gap <= self.max_missing_after and gap > self._burst(epc):
            self._bursts[epc] = (gap, self._clock())

    def _forget(self, epc: str) -> None:
        for table in (self._last_seen, self._state, self._covered, self._returning):
            table.pop(epc, None)

    def update(self, epcs: Iterable[str], source: int = 0) -> List[PresenceEvent]:
        """Record one complete inventory round of reader `source` (may be
        empty); return the events."""
        now = self._clock()
        events: List[PresenceEvent] = []
        seen_now = set(epcs)
        with self._lock:
            self._reader_round[source] = now
            events.extend(self._drop_stalled_readers(now))
            # Departures first, judged against the time before this round.
            for epc, seen in self._last_seen.items():
                if self._state[epc] != PRESENT or epc in seen_now:
                    continue
                limit = self._limit(epc)
                deadline = seen + limit
                # Every reader covering the tag must have looked past the
                # deadline: a silent reader is no evidence the tag left.
                if now - seen > limit and all(
                    self._reader_round.get(r, float("-inf")) > deadline
                    for r in self._covered[epc]
                ):
                    self._state[epc] = MISSING
                    self._departure_delays.append(now - seen)
                    events.append(PresenceEvent("left", epc, now))
            for epc in sorted(seen_now):
                self._covered.setdefault(epc, set()).add(source)
                previous = self._state.get(epc)
                if previous is None:
                    events.append(PresenceEvent("new", epc, now))
                elif previous == MISSING:
                    first = self._returning.get(epc)
                    if first is None or now - first > RETURN_WINDOW:
                        self._returning[epc] = now
                        continue
                    del self._returning[epc]
                    self._learn(epc, first - self._last_seen[epc])
                    events.append(PresenceEvent("back", epc, now))
                else:
                    gap = now - self._last_seen[epc]
                    self._sighting_gaps.append(gap)
                    self._learn(epc, gap)
                self._state[epc] = PRESENT
                self._last_seen[epc] = now
        return events

    def _drop_stalled_readers(self, now: float) -> List[PresenceEvent]:
        stalled = [
            r
            for r, at in self._reader_round.items()
            if now - at > self.reader_stall_after
        ]
        lost = []
        for reader in stalled:
            del self._reader_round[reader]
            for epc, covered in list(self._covered.items()):
                covered.discard(reader)
                if not covered:
                    self._forget(epc)
                    lost.append(PresenceEvent("lost", epc, now))
        return lost

    def is_present(self, epc: str) -> bool:
        with self._lock:
            return self._state.get(epc) == PRESENT

    def reset(self) -> None:
        """Forget every EPC, as on start (after the reader stopped reading).
        Learned miss bursts are kept: they describe the tag, not the run."""
        with self._lock:
            self._last_seen.clear()
            self._state.clear()
            self._covered.clear()
            self._reader_round.clear()
            self._returning.clear()

    def prune(self, keep: Set[str], max_age: float) -> None:
        """Forget absent EPCs outside `keep` unseen for `max_age` seconds."""
        now = self._clock()
        with self._lock:
            for epc in set(self._last_seen) | set(self._bursts):
                if epc in keep or self._state.get(epc) == PRESENT:
                    continue
                newest = max(
                    self._last_seen.get(epc, -math.inf),
                    self._bursts[epc][1] if epc in self._bursts else -math.inf,
                )
                if now - newest > max_age:
                    self._forget(epc)
                    self._bursts.pop(epc, None)

    def clear_profiles(self) -> None:
        """Drop the learned miss bursts (the RF context they describe changed)."""
        with self._lock:
            self._bursts.clear()

    def limit_for(self, epc: str) -> Tuple[float, bool]:
        """(deadline in s, at the ceiling) for one EPC."""
        with self._lock:
            return self._limit(epc), self._unreliable(epc)

    def profiles(self, decay: bool = True) -> Dict[str, List[float]]:
        """decay=False gives the stored values, stable between rounds."""
        with self._lock:
            if not decay:
                return {epc: [round(b, 3)] for epc, (b, _) in self._bursts.items()}
            return {epc: [round(self._burst(epc), 3)] for epc in self._bursts}

    def load_profiles(self, data) -> None:
        """Restore `profiles()` output; malformed entries are skipped."""
        if not isinstance(data, dict):
            return
        with self._lock:
            for epc, bursts in data.items():
                if not isinstance(epc, str) or not isinstance(bursts, list):
                    continue
                values = [
                    float(b)
                    for b in bursts
                    if isinstance(b, (int, float)) and BURST_MIN <= b <= 3600
                ]
                if values:  # older files hold a list of recent bursts
                    self._bursts[epc] = (max(values), self._clock())

    def diagnostics(self) -> dict:
        """Aggregate observed gaps; never expose the EPC-keyed tracking maps."""
        now = self._clock()
        with self._lock:
            return {
                "missing_after_s": self.missing_after,
                "max_missing_after_s": self.max_missing_after,
                "sample_limit": SAMPLE_LIMIT,
                "tracked_tags": len(self._state),
                "present_tags": sum(state == PRESENT for state in self._state.values()),
                "missing_tags": sum(state == MISSING for state in self._state.values()),
                "readers": len(self._reader_round),
                "adaptive_tags": sum(
                    self._limit(epc) > self.missing_after for epc in self._bursts
                ),
                "unreliable_tags": sum(self._unreliable(epc) for epc in self._bursts),
                "oldest_sighting_age_s": round(
                    max(
                        (max(0, now - seen) for seen in self._last_seen.values()),
                        default=0,
                    ),
                    3,
                ),
                "sighting_gap": timing_summary(self._sighting_gaps),
                "departure_delay": timing_summary(self._departure_delays),
            }

    def snapshot(self) -> Dict[str, Dict[str, object]]:
        with self._lock:
            return {
                epc: {
                    "state": self._state[epc],
                    "last_seen": seen,
                    "limit": self._limit(epc),
                }
                for epc, seen in self._last_seen.items()
            }
