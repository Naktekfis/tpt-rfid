"""
Adaptive presence v2 (optimization spec v2, §6-10 and §14).

A second presence engine that learns per tag and per reader during normal use,
without calibration. It is the acting engine by default (RFID_PRESENCE_ENGINE=v2:
it raises the alarms, PresenceMonitor is only counted); `shadow` swaps the roles.
Compare variants with scripts/rfid_presence_replay.py --variant ...=v2.

Differences from PresenceMonitor:
- Deadline from a robust quantile of trusted miss bursts (gaps a tag had while
  it stayed present), aged out after GAP_TTL. A gap that ends a missing episode
  is never learned: it may have been a real removal. Too few samples: the
  legacy rule (factor x longest burst). The deadline is frozen once suspect.
- Per reader hit probability from time-decayed counts. A miss is counted only
  once a later hit of that reader shows the tag was there all along; misses of
  an episode that ends missing are dropped. Readers that read a tag reliably
  (with hysteresis) must have looked before a departure; a stray reader not.
- Silent 0.25 s blocks of mature covering readers add evidence -log(1-p).
  Weak evidence holds a departure past the learned deadline, never past the
  legacy cap (max_missing_after): theft detection is never slower than legacy.
- A return, and a first sighting, need RETURN_HITS reads at least
  RETURN_DWELL apart within RETURN_WINDOW (a carried tool passing by is not
  a return).
- Common-mode dropout and drift (fast vs slow estimate) are detected and
  counted; drift restarts the tag's learning, never the alarm policy.
"""

from __future__ import annotations

import math
import threading
import time
from collections import Counter, deque
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from .presence import BURST_MIN, READER_STALL_AFTER, PresenceEvent
from .rfid_diagnostics import SAMPLE_LIMIT, timing_summary

PRESENT, SUSPECT, MISSING, CANDIDATE = "present", "suspect", "missing", "candidate"

# Candidate defaults from the spec; validate once on recordings, not per site.
FACTOR = 1.5
QUANTILE = 0.95
GAP_HISTORY = 128
GAP_MIN_SAMPLES = 30
GAP_TTL = 7 * 86400.0  # s (UTC)
# Short absences that ended in a return may be long miss bursts (censored:
# the deadline cut them) or brief handling. Two or more within the window
# raise the deadline at once; it falls back as they age out (asymmetric).
UNCERTAIN_WINDOW = 3600.0  # s (UTC)
UNCERTAIN_MIN = 2
SUSPECT_FRACTION = 0.5  # suspect after this share of the deadline
P_TAU = 3600.0  # s, decay of the per-reader hit estimate
FAST_TAU = 60.0  # s, decay of the fast estimate (drift)
MATURE_SUPPORT = 40.0  # effective rounds before an estimate is used
COVER_ENTER, COVER_EXIT = 0.2, 0.1
P_CAP = 0.95  # never treat a reader as certain
BLOCK = 0.25  # s, evidence block
E_MISSING = -math.log(0.01)
RETURN_HITS, RETURN_DWELL, RETURN_WINDOW = 2, 0.3, 2.5
DRIFT_DELTA = 0.25
DRIFT_PERSIST = 30.0  # s of sustained divergence
PENDING_CAP = 2000
COMMON_MIN_TAGS = 3
COMMON_EXCESS = 0.5  # observed - expected misses, as a share of eligible tags
COMMON_HOLD = 1.0  # s a dropout marks a reader


class _Link:
    """What one reader knows about one tag."""

    __slots__ = ("hs", "ns", "hf", "nf", "at", "drift_since", "covered", "pending")

    def __init__(self, hs: float = 0.0, ns: float = 0.0):
        self.hs, self.ns = hs, ns  # slow decayed hits / rounds
        self.hf, self.nf = hs, ns  # fast copy, for drift
        self.at: Optional[float] = None
        self.drift_since: Optional[float] = None
        self.covered = False
        self.pending = 0  # misses waiting for the next hit to be trusted

    @property
    def p(self) -> float:
        return (self.hs + 1) / (self.ns + 2)

    @property
    def mature(self) -> bool:
        return self.ns >= MATURE_SUPPORT

    def lower(self) -> float:
        p = self.p
        return min(P_CAP, max(0.0, p - 2 * math.sqrt(p * (1 - p) / (self.ns + 2))))

    def observe(self, now: float) -> bool:
        """Commit pending misses plus one hit; True once drift is sustained."""
        if self.at is not None:
            dt = max(0.0, now - self.at)
            slow, fast = math.exp(-dt / P_TAU), math.exp(-dt / FAST_TAU)
            self.hs, self.ns = self.hs * slow, self.ns * slow
            self.hf, self.nf = self.hf * fast, self.nf * fast
        self.at = now
        rounds = self.pending + 1
        self.pending = 0
        self.hs, self.ns = self.hs + 1, self.ns + rounds
        self.hf, self.nf = self.hf + 1, self.nf + rounds
        was = self.covered
        self.covered = self.mature and self.p >= (COVER_EXIT if was else COVER_ENTER)
        fast_p = (self.hf + 1) / (self.nf + 2)
        if self.mature and self.nf >= 20 and abs(fast_p - self.p) > DRIFT_DELTA:
            if self.drift_since is None:
                self.drift_since = now
            return now - self.drift_since >= DRIFT_PERSIST
        self.drift_since = None
        return False

    def rebase(self) -> None:
        self.hs, self.ns = self.hf, self.nf
        self.drift_since = None


class _Tag:
    __slots__ = (
        "state",
        "last_seen",
        "links",
        "gaps",
        "frozen",
        "evidence",
        "blocks",
        "hits",
        "first",
        "left_at",
        "uncertain",
    )

    def __init__(self):
        self.state = CANDIDATE
        self.last_seen = 0.0
        self.links: Dict[int, _Link] = {}
        self.gaps: deque = deque(maxlen=GAP_HISTORY)  # (seconds, utc)
        self.frozen = 0.0
        self.evidence = 0.0
        self.blocks: Dict[int, int] = {}  # reader -> last block counted
        self.hits: List[float] = []
        self.first = True
        self.left_at: Optional[float] = None
        self.uncertain: deque = deque(maxlen=16)  # (silence s, utc)


def _quantile(values: List[float], q: float) -> float:
    values = sorted(values)
    pos = q * (len(values) - 1)
    low = int(pos)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (pos - low)


class AdaptivePresence:
    def __init__(
        self,
        missing_after: float = 1.5,
        max_missing_after: float = 4.5,
        clock: Callable[[], float] = time.monotonic,
        utc: Callable[[], float] = time.time,
        reader_stall_after: float = READER_STALL_AFTER,
    ):
        self.missing_after = missing_after
        self.max_missing_after = max(missing_after, max_missing_after)
        self.reader_stall_after = reader_stall_after
        self._clock = clock
        self._utc = utc
        self._lock = threading.Lock()
        self._tags: Dict[str, _Tag] = {}
        self._reader_round: Dict[int, float] = {}
        self._dropout_until: Dict[int, float] = {}
        self._counts: Counter = Counter()
        self._departure_delays = deque(maxlen=SAMPLE_LIMIT)
        # Reader that best sees the current suspects (sum of p), or None.
        # Read without a lock by the scheduler (one attribute assignment).
        self.hint: Optional[int] = None

    # ---- learning ----

    def _limit(self, tag: _Tag) -> float:
        cutoff = self._utc() - GAP_TTL
        while tag.gaps and tag.gaps[0][1] < cutoff:
            tag.gaps.popleft()
        gaps = [g for g, _ in tag.gaps]
        if len(gaps) >= GAP_MIN_SAMPLES:
            value = FACTOR * _quantile(gaps, QUANTILE)
        else:  # cold: the legacy rule
            value = FACTOR * max(gaps) if gaps else 0.0
        recent = [g for g, at in tag.uncertain if at >= self._utc() - UNCERTAIN_WINDOW]
        if len(recent) >= UNCERTAIN_MIN:
            value = max(value, FACTOR * _quantile(recent, 0.5))
        return min(self.max_missing_after, max(self.missing_after, value))

    def limit_for(self, epc: str) -> Tuple[float, bool]:
        """(learned deadline in s, at the ceiling), as PresenceMonitor.limit_for."""
        with self._lock:
            tag = self._tags.get(epc)
            limit = self._limit(tag) if tag is not None else self.missing_after
        return limit, limit >= self.max_missing_after > self.missing_after

    def _required(self, tag: _Tag) -> Set[int]:
        covered = {r for r, link in tag.links.items() if link.covered}
        return covered or set(tag.links)

    # ---- rounds ----

    def update(self, epcs: Iterable[str], source: int = 0) -> List[PresenceEvent]:
        now = self._clock()
        seen = set(epcs)
        events: List[PresenceEvent] = []
        with self._lock:
            self._reader_round[source] = now
            events.extend(self._drop_stalled(now))
            self._common_mode(source, seen, now)
            for epc, tag in self._tags.items():
                if epc in seen or tag.state not in (PRESENT, SUSPECT):
                    continue
                link = tag.links.get(source)
                if link is not None:
                    link.pending = min(PENDING_CAP, link.pending + 1)
                self._judge(epc, tag, source, now, events)
            for epc in sorted(seen):
                self._sighting(epc, source, now, events)
            self._update_hint(now)
        return events

    def _sighting(self, epc: str, source: int, now: float, events) -> None:
        tag = self._tags.get(epc)
        if tag is None:
            tag = self._tags[epc] = _Tag()
        link = tag.links.get(source)
        if link is None:
            link = tag.links[source] = _Link()
        if tag.state in (PRESENT, SUSPECT):
            gap = now - tag.last_seen
            # trusted: the tag never went missing; longer = reader paused, not a fade
            if BURST_MIN <= gap <= self.max_missing_after:
                tag.gaps.append((gap, self._utc()))
            if link.observe(now):
                self._counts["drift_resets_total"] += 1
                for other in tag.links.values():
                    other.rebase()
                tag.gaps.clear()
            if tag.state == SUSPECT:
                self._counts["suspects_cleared_total"] += 1
            tag.state, tag.last_seen, tag.evidence = PRESENT, now, 0.0
            return
        # missing or never confirmed: misses of the absence are not trusted
        for other in tag.links.values():
            other.pending = 0
        tag.hits = [t for t in tag.hits if now - t <= RETURN_WINDOW] + [now]
        if len(tag.hits) < RETURN_HITS or tag.hits[-1] - tag.hits[0] < RETURN_DWELL:
            return
        kind = "new" if tag.first else "back"
        if kind == "back" and tag.left_at is not None:
            if tag.hits[0] - tag.left_at <= self.max_missing_after:
                # Maybe a long miss burst, maybe a short removal: kept apart
                # from the trusted gaps, used only when it repeats.
                self._counts["uncertain_returns_total"] += 1
                tag.uncertain.append((tag.hits[0] - tag.last_seen, self._utc()))
        tag.state, tag.last_seen, tag.hits, tag.first = PRESENT, now, [], False
        self._counts[kind + "_total"] += 1
        events.append(PresenceEvent(kind, epc, now))

    def _judge(self, epc: str, tag: _Tag, source: int, now: float, events) -> None:
        silent = now - tag.last_seen
        if tag.state == PRESENT:
            limit = self._limit(tag)
            if silent <= SUSPECT_FRACTION * limit:
                return
            tag.state, tag.frozen, tag.evidence, tag.blocks = SUSPECT, limit, 0.0, {}
            self._counts["suspects_total"] += 1
        link = tag.links.get(source)
        block = int(silent / BLOCK)
        if link is not None and link.covered and tag.blocks.get(source, -1) < block:
            tag.blocks[source] = block
            tag.evidence += -math.log(1 - link.lower())
        if silent <= tag.frozen:
            return
        deadline = tag.last_seen + tag.frozen
        # A stalled reader (dropped from _reader_round) is not waited for.
        required = self._required(tag) & set(self._reader_round)
        if not required or not all(
            self._reader_round.get(r, -math.inf) > deadline for r in required
        ):
            return  # a silent reader is no evidence
        informed = any(tag.links[r].covered for r in required)
        if informed and tag.evidence >= E_MISSING:
            reason = "verified_absence"
        elif not informed:
            reason = "insufficient_profile"
        elif silent > self.max_missing_after:
            reason = "deadline"
        else:
            return  # weak evidence: wait, at most until the legacy cap
        if any(self._dropout_until.get(r, -math.inf) > now for r in required):
            self._counts["left_during_common_mode_total"] += 1
        for other in tag.links.values():
            other.pending = 0
        tag.state, tag.left_at, tag.hits = MISSING, now, []
        self._counts["left_total"] += 1
        self._counts["left_" + reason + "_total"] += 1
        self._departure_delays.append(silent)
        events.append(PresenceEvent("left", epc, now))

    def _common_mode(self, source: int, seen: Set[str], now: float) -> None:
        expected = observed = 0.0
        eligible = 0
        for epc, tag in self._tags.items():
            link = tag.links.get(source)
            if tag.state != PRESENT or link is None or not link.covered:
                continue
            eligible += 1
            expected += 1 - link.p
            observed += epc not in seen
        if eligible >= COMMON_MIN_TAGS and (observed - expected) / eligible >= (
            COMMON_EXCESS
        ):
            if self._dropout_until.get(source, -math.inf) <= now:
                self._counts["common_mode_dropouts_total"] += 1
            self._dropout_until[source] = now + COMMON_HOLD

    def _drop_stalled(self, now: float) -> List[PresenceEvent]:
        stalled = [
            r
            for r, at in self._reader_round.items()
            if now - at > self.reader_stall_after
        ]
        for reader in stalled:
            del self._reader_round[reader]
        lost = []
        if stalled:
            for epc, tag in self._tags.items():
                if tag.state in (PRESENT, SUSPECT) and not (
                    self._required(tag) & set(self._reader_round)
                ):
                    tag.state, tag.first, tag.hits = CANDIDATE, True, []
                    self._counts["lost_total"] += 1
                    lost.append(PresenceEvent("lost", epc, now))
        return lost

    def _update_hint(self, now: float) -> None:
        scores: Dict[int, float] = {}
        for tag in self._tags.values():
            if tag.state != SUSPECT:
                continue
            for r, link in tag.links.items():
                if r in self._reader_round and link.covered:
                    scores[r] = scores.get(r, 0.0) + link.p
        best = max(scores, key=scores.get, default=None)
        self.hint = best if best is not None and scores[best] > 0 else None

    # ---- lifecycle ----

    def reset(self) -> None:
        """Forget runtime state (boot, stall, experiment); keep what was learned."""
        with self._lock:
            for tag in self._tags.values():
                tag.state, tag.first, tag.hits, tag.left_at = CANDIDATE, True, [], None
                for link in tag.links.values():
                    link.pending = 0
            self._reader_round.clear()
            self._dropout_until.clear()
            self.hint = None

    def clear_profiles(self) -> None:
        """Forget learned gaps and link estimates; keep each tag's runtime state."""
        with self._lock:
            for tag in self._tags.values():
                tag.gaps.clear()
                tag.uncertain.clear()
                tag.links = {r: _Link() for r in tag.links}

    def profiles(self) -> dict:
        with self._lock:
            return {
                epc: {
                    "gaps": [[round(g, 3), round(at)] for g, at in tag.gaps],
                    "uncertain": [[round(g, 3), round(at)] for g, at in tag.uncertain],
                    "links": {
                        str(r): [round(link.hs, 3), round(link.ns, 3)]
                        for r, link in tag.links.items()
                    },
                }
                for epc, tag in self._tags.items()
                if tag.gaps or tag.links or tag.uncertain
            }

    def load_profiles(self, data) -> None:
        """Restore `profiles()` output; malformed entries are skipped."""
        if not isinstance(data, dict):
            return
        with self._lock:
            for epc, item in data.items():
                if not isinstance(epc, str) or not isinstance(item, dict):
                    continue
                tag = _Tag()
                for key in ("gaps", "uncertain"):
                    for pair in item.get(key) or []:
                        if _numbers(pair, 2) and BURST_MIN <= pair[0] <= 3600:
                            getattr(tag, key).append((float(pair[0]), float(pair[1])))
                links = item.get("links")
                for reader, pair in (links if isinstance(links, dict) else {}).items():
                    if (
                        reader.isdigit()
                        and _numbers(pair, 2)
                        and 0 <= pair[0] <= pair[1] <= 1e7
                    ):
                        link = _Link(float(pair[0]), float(pair[1]))
                        link.covered = link.mature and link.p >= COVER_ENTER
                        tag.links[int(reader)] = link
                if tag.gaps or tag.links:
                    self._tags[epc] = tag

    def diagnostics(self) -> dict:
        """Aggregates only; never EPCs."""
        with self._lock:
            states = Counter(tag.state for tag in self._tags.values())
            lifecycle = Counter()
            for tag in self._tags.values():
                if len(tag.gaps) >= GAP_MIN_SAMPLES or any(
                    link.mature for link in tag.links.values()
                ):
                    lifecycle["mature"] += 1
                elif tag.gaps or any(link.ns for link in tag.links.values()):
                    lifecycle["learning"] += 1
                else:
                    lifecycle["cold"] += 1
                if any(link.drift_since is not None for link in tag.links.values()):
                    lifecycle["drift_candidate"] += 1
            return {
                "engine": "adaptive_v2",
                "tracked_tags": len(self._tags),
                "states": dict(states),
                "profiles": dict(lifecycle),
                **dict(self._counts),
                "departure_delay": timing_summary(self._departure_delays),
                "scheduler_hint": self.hint,
            }


def _numbers(pair, length: int) -> bool:
    return (
        isinstance(pair, list)
        and len(pair) == length
        and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            for v in pair
        )
    )
