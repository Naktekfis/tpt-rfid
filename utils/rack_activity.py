"""
Camera "rack activity gate" for the UHF tool alarm (stage 1).

A tool can only leave the rack in someone's hand, so before an alarm the
camera is asked whether anything moved in the reach zone in front of the rack
over [last_seen - WINDOW_BEFORE, decision time]:

- "activity": somebody reached in: alarm now.
- "unknown": the camera cannot tell (off, stale, lights switched, moved,
  zones unset, self-test failing): alarm now, as without a camera.
- "quiet": nobody was there, so the "left" is probably an RF read gap: the
  alarm is held until the tool is back or activity shows up. Past the hold
  the unit shows "unknown" (belum terbaca) and stays held (enforce); camera
  "unknown" lasting RackGate.unknown_seconds also ends the hold in an alarm.

`RackActivity` samples the camera at SAMPLE_HZ (ticked by the security clip
thread) with MOG2 background subtraction on a small crop of the zones;
`verdict()` is a pure function over those samples, shared with the tests and
the replay script. `RackGate` holds the mode (off/shadow/enforce), the
decision log and the counters.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import Counter, deque
from typing import Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

LOG_MAX_BYTES = 20 * 1024 * 1024  # rack_gate.jsonl rotates to .1 above this
SAMPLE_HZ = 5
WINDOW_BEFORE = 5.0  # s before last_seen that belong to the decision
MIN_COVERAGE = 0.8  # samples present / samples expected in the window
MAX_SAMPLE_GAP = 1.0  # s; a longer hole in the window means "unknown"
MAX_FRAME_AGE = 0.5  # s; older frames are skipped (lower coverage)
SCALE = 160  # px, longest side of the processed crop
GLOBAL_FOREGROUND = 0.5  # fraction of the crop: lights or exposure, not a hand
GLOBAL_MEAN_JUMP = 25.0  # gray levels between two samples
WARMUP_SECONDS = 3.0  # after a global change the model relearns
FROZEN_SAMPLES = 10  # identical crops in a row: the driver repeats a frame
MOG2_HISTORY = 300
MOG2_VAR_THRESHOLD = 25
REACH_MIN = 0.02  # foreground fraction of the reach zone
BLOB_MIN = 30  # px at SCALE, largest foreground blob in the reach zone
BUFFER_SECONDS = 600.0
MOVE_CHECK_SECONDS = 60.0
MOVE_MAX_SHIFT = 4.0  # px at SCALE
MOVE_MIN_RESPONSE = 0.2
MOVE_CLEAR_CHECKS = 3  # passing move checks in a row clear "camera moved"
DARK_MEAN, FLAT_STD = 18.0, 3.0  # as security.frame_condition: no usable view
CHECK_MIN_WINDOW = 3.0  # s a held record's check looks back at least
CHECK_OVERLAP = 1.0  # s a held record's next check reaches back (frame lag)
SELFTEST_SIZE = 20
SELFTEST_MAX_MISSES = 2  # more misses than this in the last 20: zones are wrong
UNKNOWN_FLAGS = ("global_change", "warmup", "frozen", "camera_moved")
MODES = ("off", "shadow", "enforce")


def verdict(samples: List[dict], start: float, end: float, rate: float = SAMPLE_HZ):
    """(verdict, reason, stats) of the samples in [start, end]."""
    window = sorted(
        (s for s in samples if start <= s["t"] <= end), key=lambda s: s["t"]
    )
    flags = sorted({f for s in window for f in s.get("flags") or ()})
    expected = max(1.0, (end - start) * rate)
    stats = {
        "max_reach": round(max((s["reach"] for s in window), default=0.0), 4),
        "active_s": round(sum(1 for s in window if s["active"]) / rate, 2),
        "coverage": round(min(1.0, len(window) / expected), 3),
        "flags": flags,
    }
    times = [start] + [s["t"] for s in window] + [end]
    if stats["coverage"] < MIN_COVERAGE:
        return "unknown", "coverage", stats
    if max(b - a for a, b in zip(times, times[1:])) > MAX_SAMPLE_GAP:
        return "unknown", "gap", stats
    bad = [f for f in flags if f in UNKNOWN_FLAGS]
    if bad:
        return "unknown", bad[0], stats
    if any(s["active"] for s in window):
        return "activity", "reach", stats
    return "quiet", "no_reach", stats


def parse_zones(data) -> dict:
    """Validated zones: reach polygon, exclude polygons, optional approach.
    Points are normalized (0..1) [x, y]. Raises ValueError."""

    def polygon(value, name):
        if not isinstance(value, list) or len(value) < 3:
            raise ValueError(name + ": need a polygon of at least 3 points")
        out = []
        for point in value:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ValueError(name + ": a point is [x, y]")
            for v in point:
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    raise ValueError(name + ": coordinates are numbers")
                if not 0.0 <= v <= 1.0:
                    raise ValueError(name + ": coordinates are within 0..1")
            out.append([float(point[0]), float(point[1])])
        xs, ys = [x for x, _ in out], [y for _, y in out]
        if max(xs) - min(xs) < 0.02 or max(ys) - min(ys) < 0.02:
            raise ValueError(name + ": polygon is too small")
        return out

    if not isinstance(data, dict):
        raise ValueError("zones must be an object")
    exclude = data.get("exclude") or []
    if not isinstance(exclude, list):
        raise ValueError("exclude must be a list of polygons")
    approach = data.get("approach")

    def number(key, default, low, high):
        value = data.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(key + " must be a number")
        if not low <= value <= high:
            raise ValueError("{} must be within {}..{}".format(key, low, high))
        return value

    return {
        "reach": polygon(data.get("reach"), "reach"),
        "exclude": [polygon(p, "exclude") for p in exclude],
        "approach": polygon(approach, "approach") if approach else None,
        # A camera on the rack facing the room: "at the rack" = a big blob.
        "min_reach": float(number("min_reach", REACH_MIN, 0.001, 1.0)),
        "min_blob": int(number("min_blob", BLOB_MIN, 1, 100000)),
    }


class NullActivity:
    """No camera evidence: every verdict is "unknown" (the alarm as before)."""

    enabled = False

    def tick(self) -> None:
        pass

    def add_listener(self, callback) -> None:
        pass

    def verdict(self, start: float, end: float):
        return (
            "unknown",
            "camera_off",
            {
                "max_reach": 0.0,
                "active_s": 0.0,
                "coverage": 0.0,
                "flags": [],
            },
        )

    def self_test(self, start: float, end: float) -> None:
        pass

    def overlay_jpeg(self) -> Optional[bytes]:
        return None

    def save_zones(self, data) -> None:
        raise RuntimeError("camera gate is off")

    def diagnostics(self) -> dict:
        return {"enabled": False}


class RackActivity:
    enabled = True

    def __init__(
        self,
        camera,
        zones_path: str,
        clock: Callable[[], float] = time.monotonic,
        condition: Callable[[], str] = lambda: "healthy",
        dark_quiet: bool = False,
    ):
        self.camera = camera
        # RFID_RACK_GATE_DARK_QUIET: a dark view (suspected obstruction) with
        # frames arriving is judged from the samples instead of "unknown".
        self.dark_quiet = dark_quiet
        self.zones_path = zones_path
        self._clock = clock
        self.condition = condition  # SecurityService.condition
        self._lock = threading.Lock()
        self._samples: deque = deque(maxlen=int(BUFFER_SECONDS * SAMPLE_HZ))
        self._listeners: List[Callable[[dict], None]] = []
        self._selftest: deque = deque(maxlen=SELFTEST_SIZE)
        self.zones: Optional[dict] = None
        self._reference = None
        self._load_zones()

    # ---- zones ----

    def _reference_path(self) -> str:
        return os.path.splitext(self.zones_path)[0] + "_ref.png"

    def _load_zones(self) -> None:
        self._reset_model()
        self.zones, self._reference = None, None
        try:
            with open(self.zones_path) as handle:
                zones = parse_zones(json.load(handle))
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            logger.exception("Rack gate: cannot read zones %s", self.zones_path)
            return
        import cv2

        reference = cv2.imread(self._reference_path(), cv2.IMREAD_GRAYSCALE)
        if reference is None:
            logger.warning("Rack gate: zones without reference image; gate unknown")
            return
        self.zones, self._reference = zones, reference

    def save_zones(self, data) -> None:
        """Validate and store zones plus the current view as the reference
        for the camera-moved check. ValueError: bad zones; RuntimeError: no
        current frame."""
        import cv2

        zones = parse_zones(data)
        frame, _ = self.camera.read_stamped()
        if frame is None:
            raise RuntimeError("no current camera frame")
        crop = self._prepare(frame, self._geometry(zones, frame.shape))
        directory = os.path.dirname(self.zones_path) or "."
        os.makedirs(directory, exist_ok=True)
        # Reference first, then the zones that name it; each fsynced and
        # replaced atomically so a power cut leaves the old pair or the new.
        reference = self._reference_path()
        png_temp = reference + ".tmp.png"  # imwrite picks the codec by suffix
        if not cv2.imwrite(png_temp, crop):
            raise OSError("cannot write " + png_temp)
        with open(png_temp, "rb") as handle:
            os.fsync(handle.fileno())
        os.replace(png_temp, reference)
        temp = self.zones_path + ".tmp"
        with open(temp, "w") as handle:
            json.dump(dict(zones, reference=os.path.basename(reference)), handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.zones_path)
        with self._lock:
            self._selftest.clear()  # earlier results judged other zones
            self._load_zones()

    def _reset_model(self) -> None:
        self._model = None
        self._geo = None
        self._prev = None
        self._prev_stamp = None
        self._same = 0
        self._warm_until = 0.0
        self._next_move_check = 0.0
        self.moved = False
        self._move_ok = 0
        self._dark = False
        self.move_check: Optional[dict] = None
        self._last_fg = None

    @staticmethod
    def _geometry(zones: dict, shape) -> dict:
        """Crop box (px) of all zones and their masks at SCALE."""
        import cv2
        import numpy as np

        height, width = shape[:2]
        polygons = [zones["reach"]] + zones["exclude"]
        if zones["approach"]:
            polygons.append(zones["approach"])
        xs = [x * width for p in polygons for x, _ in p]
        ys = [y * height for p in polygons for _, y in p]
        x0, x1 = int(max(0, min(xs))), int(min(width, max(xs) + 1))
        y0, y1 = int(max(0, min(ys))), int(min(height, max(ys) + 1))
        scale = SCALE / float(max(x1 - x0, y1 - y0, 1))
        size = (
            max(1, int(round((x1 - x0) * scale))),
            max(1, int(round((y1 - y0) * scale))),
        )

        def mask(polygon):
            out = np.zeros((size[1], size[0]), np.uint8)
            points = np.array(
                [
                    [(x * width - x0) * scale, (y * height - y0) * scale]
                    for x, y in polygon
                ],
                np.int32,
            )
            cv2.fillPoly(out, [points], 255)
            return out > 0

        reach = mask(zones["reach"])
        for polygon in zones["exclude"]:
            reach &= ~mask(polygon)
        approach = mask(zones["approach"]) if zones["approach"] else None
        return {
            "box": (x0, y0, x1, y1),
            "size": size,
            "reach": reach,
            "approach": approach,
        }

    @staticmethod
    def _prepare(frame, geo: dict):
        import cv2

        x0, y0, x1, y1 = geo["box"]
        crop = cv2.resize(
            frame[y0:y1, x0:x1], geo["size"], interpolation=cv2.INTER_AREA
        )
        if crop.ndim == 3:
            crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(crop, (5, 5), 0)

    # ---- sampling (security clip thread, SAMPLE_HZ) ----

    def add_listener(self, callback: Callable[[dict], None]) -> None:
        self._listeners.append(callback)

    def tick(self) -> None:
        with self._lock:
            sample = self._sample()
            if sample is not None:
                self._samples.append(sample)
        if sample is None:
            return
        for callback in list(self._listeners):
            try:
                callback(sample)
            except Exception:  # listener boundary: sampling goes on
                logger.exception("Rack gate listener failed")

    def _sample(self) -> Optional[dict]:
        zones = self.zones
        if zones is None:
            return None
        min_reach, min_blob = zones["min_reach"], zones["min_blob"]
        import cv2
        import numpy as np

        frame, stamp = self.camera.read_stamped()
        now = self._clock()
        # A stale or repeated frame is no observation: it only lowers coverage.
        if frame is None or now - stamp > MAX_FRAME_AGE or stamp == self._prev_stamp:
            return None
        self._prev_stamp = stamp
        if self._geo is None:
            self._geo = self._geometry(self.zones, frame.shape)
        geo = self._geo
        gray = self._prepare(frame, geo)
        self._dark = float(gray.mean()) < DARK_MEAN
        flags = []
        prev, self._prev = self._prev, gray
        if prev is not None and prev.shape == gray.shape:
            self._same = self._same + 1 if not cv2.absdiff(gray, prev).any() else 0
        # A dark view repeats exactly; with dark_quiet a fresh stamp is enough.
        if self._same >= FROZEN_SAMPLES and not (self.dark_quiet and self._dark):
            flags.append("frozen")
        if self._model is None:
            self._model = cv2.createBackgroundSubtractorMOG2(
                history=MOG2_HISTORY,
                varThreshold=MOG2_VAR_THRESHOLD,
                detectShadows=True,
            )
        raw = self._model.apply(gray)
        fg = cv2.morphologyEx(
            np.where(raw == 255, 255, 0).astype(np.uint8),
            cv2.MORPH_OPEN,
            np.ones((3, 3), np.uint8),
        )
        jump = (
            prev is not None
            and abs(float(gray.mean()) - float(prev.mean())) >= GLOBAL_MEAN_JUMP
        )
        if jump or (fg > 0).mean() > GLOBAL_FOREGROUND:
            # Lights or exposure changed the whole view: relearn from this frame.
            self._model.apply(gray, learningRate=1)
            self._warm_until = now + WARMUP_SECONDS
            flags.append("global_change")
            fg[:] = 0
        elif now < self._warm_until:
            flags.append("warmup")
        self._last_fg = fg
        zone = (fg > 0) & geo["reach"]
        reach = float(zone.sum()) / max(1, int(geo["reach"].sum()))
        blob = 0
        if reach >= min_reach:
            count, _, stats, _ = cv2.connectedComponentsWithStats(
                zone.astype(np.uint8), connectivity=8
            )
            blob = int(stats[1:, cv2.CC_STAT_AREA].max()) if count > 1 else 0
        approach = 0.0
        if geo["approach"] is not None:
            approach = float(((fg > 0) & geo["approach"]).sum()) / max(
                1, int(geo["approach"].sum())
            )
        if now >= self._next_move_check:
            self._next_move_check = now + MOVE_CHECK_SECONDS
            self._check_moved(gray.shape)
        if self.moved:
            flags.append("camera_moved")
        return {
            "t": round(stamp, 3),
            "reach": round(reach, 4),
            "approach": round(approach, 4),
            "active": reach >= min_reach and blob >= min_blob and not flags,
            "flags": flags,
        }

    def _check_moved(self, shape) -> None:
        """Phase correlation of the saved reference against the learned
        background: a shifted view means the zones no longer fit."""
        import cv2
        import numpy as np

        background = (
            self._model.getBackgroundImage() if self._model is not None else None
        )
        if background is None:
            return
        if background.ndim == 3:
            background = cv2.cvtColor(background, cv2.COLOR_BGR2GRAY)
        if float(background.mean()) < DARK_MEAN or float(background.std()) < FLAT_STD:
            # Dark or flat: no texture to correlate; neither moved nor fine.
            self.move_check = {"shift": None, "response": None, "reason": "dark"}
            return
        if self._reference.shape != background.shape:
            self.moved = True
            self.move_check = {"shift": None, "response": None, "reason": "size"}
            return
        (dx, dy), response = cv2.phaseCorrelate(
            np.float32(self._reference), np.float32(background)
        )
        shift = (dx * dx + dy * dy) ** 0.5
        self.move_check = {"shift": round(shift, 2), "response": round(response, 3)}
        if shift > MOVE_MAX_SHIFT or response < MOVE_MIN_RESPONSE:
            if not self.moved:
                logger.warning(
                    "Rack gate: camera moved (%s); save the zones again",
                    self.move_check,
                )
            self.moved = True  # until the zones are saved or checks pass again
            self._move_ok = 0
            return
        self._move_ok += 1
        if self.moved and self._move_ok >= MOVE_CLEAR_CHECKS:
            logger.info("Rack gate: camera view matches the zones again")
            self.moved = False

    # ---- decisions ----

    def _window(self, start: float, end: float) -> List[dict]:
        with self._lock:
            window = []
            for sample in reversed(self._samples):
                if sample["t"] < start:
                    break
                if sample["t"] <= end:
                    window.append(sample)
        return window

    def _health(self) -> Optional[str]:
        condition = self.condition()
        dark_ok = (
            self.dark_quiet and condition == "suspected_obstruction" and self._dark
        )
        if condition != "healthy" and not dark_ok:
            return "camera_" + str(condition)
        if self.zones is None:
            return "zones_unset"
        if self.moved:
            return "camera_moved"
        return None

    def self_test_failing(self) -> bool:
        return list(self._selftest).count(False) > SELFTEST_MAX_MISSES

    def verdict(self, start: float, end: float):
        result = verdict(self._window(start, end), start, end)
        reason = self._health() or ("self_test" if self.self_test_failing() else None)
        if reason:
            return "unknown", reason, result[2]
        return result

    def self_test(self, start: float, end: float) -> None:
        """A left/back during a station session is a real hand at the rack:
        its window should show activity."""
        if self._health():
            return
        kind = verdict(self._window(start, end), start, end)[0]
        if kind != "unknown":
            self._selftest.append(kind == "activity")

    # ---- admin ----

    def overlay_jpeg(self) -> Optional[bytes]:
        import cv2
        import numpy as np

        from .security import encode_jpeg

        frame, _ = self.camera.read_stamped()
        if frame is None:
            return None
        height, width = frame.shape[:2]
        geo, fg, zones = self._geo, self._last_fg, self.zones
        if geo is not None and fg is not None:
            x0, y0, x1, y1 = geo["box"]
            mask = (
                cv2.resize(fg, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST) > 0
            )
            region = frame[y0:y1, x0:x1]
            region[mask] = (0.5 * region[mask] + [0, 0, 127]).astype(np.uint8)
        if zones is not None:
            colours = [(zones["reach"], (0, 200, 0))]
            colours += [(p, (0, 0, 220)) for p in zones["exclude"]]
            if zones["approach"]:
                colours.append((zones["approach"], (0, 200, 220)))
            for polygon, colour in colours:
                points = np.array(
                    [[x * width, y * height] for x, y in polygon], np.int32
                )
                cv2.polylines(frame, [points], True, colour, 2)
        return encode_jpeg(frame)

    def diagnostics(self) -> dict:
        now = self._clock()
        with self._lock:
            last = self._samples[-1] if self._samples else None
            recent = [s for s in self._samples if s["t"] >= now - 60]
        return {
            "enabled": True,
            "zones_set": self.zones is not None,
            "health": self._health() or "ok",
            "camera_moved": self.moved,
            "move_check": self.move_check,
            "last_sample_age_s": round(now - last["t"], 2) if last else None,
            "coverage_60s": round(min(1.0, len(recent) / (60.0 * SAMPLE_HZ)), 3),
            "self_test": {
                "results": len(self._selftest),
                "activity": list(self._selftest).count(True),
                "failing": self.self_test_failing(),
            },
        }


class RackGate:
    """Mode, decision log and counters around an activity source.

    `decide()` judges one "left"; a quiet verdict returns a hold record. In
    enforce mode the caller keeps the alarm back while the record is held; in
    shadow mode the alarm goes off as before and the record only follows the
    tool for the log. `finish()` writes the record with its outcome."""

    def __init__(
        self,
        activity,
        mode: str = "off",
        hold_seconds: float = 60.0,
        log_path: Optional[str] = None,
        on_hold: Optional[Callable[[dict], Optional[str]]] = None,
        unknown_seconds: float = 15.0,
    ):
        if mode not in MODES:
            logger.warning("RACK_GATE_MODE=%r unknown; gate off", mode)
            mode = "off"
        self.activity = activity
        self.mode = mode
        self.hold_seconds = hold_seconds
        self.log_path = log_path
        self.on_hold = on_hold  # audit clip; returns the security event id
        # A held record survives "unknown" (lights on, a warmup) this long (s).
        self.unknown_seconds = unknown_seconds
        self._counts: Counter = Counter()
        self._lock = threading.Lock()

    @property
    def enforce(self) -> bool:
        return self.mode == "enforce"

    def decide(
        self, tool_id, epc: str, last_seen: float, now: float
    ) -> Tuple[str, dict]:
        kind, reason, stats = self.activity.verdict(last_seen - WINDOW_BEFORE, now)
        record = {
            "tool_id": tool_id,
            "epc": epc,
            "last_seen": round(last_seen, 3),
            "decided_at": round(now, 3),
            "verdict": kind,
            "reason": reason,
            **stats,
            "mode": self.mode,
            "due": last_seen + self.hold_seconds,
            "checked_to": now,
        }
        self._counts["verdict_" + kind] += 1
        if kind == "quiet" and self.enforce and self.on_hold is not None:
            try:
                record["audit_event"] = self.on_hold(record)
            except Exception:  # callback boundary: the hold itself must go on
                logger.exception("Rack gate audit clip failed")
        if kind != "quiet":
            self.finish(record, "alarm", now)
        return kind, record

    def check(self, record: dict, now: float) -> str:
        """Verdict of a held record so far: "quiet" keeps holding."""
        return self.activity.verdict(record["last_seen"] - WINDOW_BEFORE, now)[0]

    def check_since(self, record: dict, now: float) -> str:
        """Verdict of a held record since its last check, so one old gap or
        an expired buffer cannot end a long hold. "unknown" only once it has
        lasted `unknown_seconds`; until then it reads as "quiet"."""
        # a floor on the window: one late or dropped frame must not read "unknown"
        start = max(
            record["last_seen"] - WINDOW_BEFORE,
            min(record["checked_to"] - CHECK_OVERLAP, now - CHECK_MIN_WINDOW),
        )
        kind = self.activity.verdict(start, now)[0]
        record["checked_to"] = now
        if kind != "unknown":
            record.pop("unknown_since", None)
            return kind
        since = record.setdefault("unknown_since", start)
        return "unknown" if now - since >= self.unknown_seconds else "quiet"

    def finish(self, record: dict, outcome: str, at: float) -> None:
        skip = ("due", "checked_to", "unknown_since", "faded")
        line = {k: v for k, v in record.items() if k not in skip}
        line.update(outcome=outcome, outcome_at=round(at, 3))
        self._counts["outcome_" + outcome] += 1
        if outcome == "back" and record["verdict"] == "quiet":
            self._counts[
                "gate_avoided" if record["mode"] == "enforce" else "shadow_would_avoid"
            ] += 1
        if outcome == "timeout":
            self._counts["gate_timeout"] += 1
        if not self.log_path:
            return
        try:
            with self._lock:
                if (
                    os.path.exists(self.log_path)
                    and os.path.getsize(self.log_path) > LOG_MAX_BYTES
                ):
                    os.replace(self.log_path, self.log_path + ".1")
                with open(self.log_path, "a") as handle:
                    handle.write(json.dumps(line, separators=(",", ":")) + "\n")
        except OSError:
            self._counts["log_failures"] += 1
            logger.exception("Rack gate: cannot write %s", self.log_path)

    def self_test(self, start: float, end: float) -> None:
        if self.mode != "off":
            self.activity.self_test(start, end)

    def diagnostics(self) -> Dict:
        return {
            "mode": self.mode,
            "hold_seconds": self.hold_seconds,
            "counts": dict(self._counts),
            "camera": self.activity.diagnostics(),
        }
