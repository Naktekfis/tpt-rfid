"""Private alarm evidence and conservative camera-health monitoring.

No face analysis. A uniformly dark/flat image is only suspected obstruction or
poor lighting. Evidence is append-only; the image budget stops new captures
rather than deleting existing files.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import re
import shutil
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)
EVENT_ID = re.compile(r"^[a-f0-9]{32}$")
# Event clips: a rolling buffer keeps the last CLIP_PRE_SECONDS of camera
# frames, so a clip also shows what happened before the alarm.
CLIP_FPS = 5
CLIP_PRE_SECONDS = 20.0
CLIP_POST_SECONDS = 10.0
CLIP_JPEG_QUALITY = 70


EVIDENCE_MAX_WIDTH = 640  # a photobooth countdown puts the camera at 4K


def encode_jpeg(frame, quality=80, max_width=None):
    import cv2

    if max_width and frame.shape[1] > max_width:
        h, w = frame.shape[:2]
        frame = cv2.resize(frame, (max_width, int(h * max_width / w)), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return encoded.tobytes()


class ClipRecorder:
    """Rolling JPEG buffer of the camera. `begin(event_id)` takes the buffered
    past as the start of a clip; `tick()` adds frames and returns the clips
    whose CLIP_POST_SECONDS have passed, as (event_id, [(offset_s, jpeg)])."""

    def __init__(self, camera, clock=time.monotonic, pre=CLIP_PRE_SECONDS,
                 post=CLIP_POST_SECONDS):
        self.camera = camera
        self.pre = pre
        self.post = post
        self._clock = clock
        self._lock = threading.Lock()
        self._frames = deque()  # (monotonic time, jpeg)
        self._pending = []  # [event_id, started, frames]

    def begin(self, event_id):
        with self._lock:
            self._pending.append([event_id, self._clock(), list(self._frames)])

    def tick(self):
        now = self._clock()
        frame = self.camera.read()
        jpeg = encode_jpeg(frame, CLIP_JPEG_QUALITY, EVIDENCE_MAX_WIDTH) if frame is not None else None
        with self._lock:
            if jpeg is not None:
                self._frames.append((now, jpeg))
                for pending in self._pending:
                    pending[2].append((now, jpeg))
            while self._frames and self._frames[0][0] < now - self.pre:
                self._frames.popleft()
            done = [p for p in self._pending if now - p[1] >= self.post]
            self._pending = [p for p in self._pending if now - p[1] < self.post]
        return [self._clip(p) for p in done]

    def flush(self):
        """Every unfinished clip with the frames it has (on shutdown)."""
        with self._lock:
            done, self._pending = self._pending, []
        return [self._clip(p) for p in done]

    @staticmethod
    def _clip(pending):
        event_id, started, frames = pending
        return event_id, [(round(t - started, 2), jpeg) for t, jpeg in frames]


def utc_now():
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def frame_condition(frame):
    """Small grayscale sample; numpy comes with optional OpenCV, loaded lazily."""
    if frame is None:
        return "unavailable"
    import numpy as np

    sample = np.asarray(frame)[::8, ::8]
    if sample.size == 0:
        return "unavailable"
    if sample.ndim == 3:
        sample = sample.mean(axis=2)
    # Bright flat surfaces can also be a cover. Never claim verified tampering.
    if float(sample.mean()) < 18 or float(sample.std()) < 3:
        return "suspected_obstruction"
    return "healthy"


class ObstructionDetector:
    """Camera cover check that learns what the healthy scene looks like.

    Brightness alone misses a cover that lets light through and flags a dim
    room (Bosch VCA tamper note; LeDat98/CameraTamperingDetection compares
    edge histograms to a baseline for the same reason). So, on a 160x120
    grayscale copy: dark or flat is a cover as before; otherwise the frame is
    split into 12x16 blocks and a block counts as "textured" when Canny finds
    edges in it. While healthy, the textured blocks are averaged into a slow
    reference. A frame that keeps under `lost_fraction` of the reference's
    textured blocks has lost the scene: a hand, paper or sticker over the lens
    rather than a person walking by, who adds edges of their own. The
    SecurityService debounce then requires that for several seconds.
    """

    GRID = (12, 16)  # blocks of 10x10 px on the 160x120 copy

    def __init__(self, lost_fraction: float = 0.2, learn_rate: float = 0.05,
                 min_reference_blocks: int = 20, warmup_frames: int = 10):
        self.lost_fraction = lost_fraction
        self.learn_rate = learn_rate
        self.min_reference_blocks = min_reference_blocks
        self.warmup_frames = warmup_frames  # healthy frames before comparing
        self.reference = None  # per-block edge density, healthy frames only
        self._learned = 0

    def condition(self, frame):
        base = frame_condition(frame)
        if base != "healthy":
            return base
        try:
            import cv2
        except ImportError:
            return base
        import numpy as np

        small = cv2.resize(np.asarray(frame), (160, 120), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if small.ndim == 3 else small
        edges = cv2.Canny(gray, 50, 150) > 0
        rows, cols = self.GRID
        density = edges.reshape(rows, 120 // rows, cols, 160 // cols).mean(axis=(1, 3))
        textured = density > 0.02
        if self.reference is not None and self._learned >= self.warmup_frames:
            ref_textured = self.reference > 0.02
            known = int(ref_textured.sum())
            if known >= self.min_reference_blocks:
                kept = int((ref_textured & textured).sum()) / known
                if kept < self.lost_fraction:
                    return "suspected_obstruction"
        if self.reference is None:
            self.reference = density
        else:
            self.reference = (1 - self.learn_rate) * self.reference + self.learn_rate * density
        self._learned += 1
        return "healthy"


class EvidenceStore:
    def __init__(self, directory, max_storage_bytes=200 * 1024 * 1024):
        self.directory = Path(directory)
        self.max_storage_bytes = max_storage_bytes
        self._lock = threading.RLock()
        # Thousands of records and clip frames on the SD card took seconds to
        # rescan per request (Home timed out); scan once, then track writes.
        # shortcut: files changed outside this store are not seen until restart.
        self._events = None  # event_id -> record
        self._used = None  # bytes of stored .jpg

    def _prepare(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(str(self.directory), 0o700)

    def _atomic(self, path, data):
        temporary = self.directory / ("." + uuid.uuid4().hex)
        try:
            with temporary.open("xb") as handle:
                os.chmod(str(temporary), 0o600)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(str(temporary), str(path))
        finally:
            if temporary.exists():
                temporary.unlink()

    def save(self, event):
        with self._lock:
            self._prepare()
            previous = self.get(event["event_id"])
            if previous and previous.get("acknowledged_at"):
                event["acknowledged_at"] = previous["acknowledged_at"]
            # The stored clip outcome wins over a caller's stale "recording".
            clip = (previous or {}).get("clip")
            if clip and clip.get("status") != "recording":
                event["clip"] = clip
            self._write_event(event)

    def _write_event(self, event):
        self._atomic(self.directory / (event["event_id"] + ".json"),
                     json.dumps(event, ensure_ascii=False).encode("utf-8"))
        if self._events is not None:
            self._events[event["event_id"]] = dict(event)

    def get(self, event_id):
        if not EVENT_ID.fullmatch(event_id):
            return None
        try:
            with (self.directory / (event_id + ".json")).open() as handle:
                return json.load(handle)
        except FileNotFoundError:
            return None

    def events(self, limit=100):
        with self._lock:
            if self._events is None:
                if not self.directory.exists():
                    return []
                loaded = {}
                for path in self.directory.glob("*.json"):
                    try:
                        event = self.get(path.stem)
                    except (OSError, ValueError):
                        logger.warning("Invalid security event %s", path.name)
                        continue
                    if event:
                        loaded[path.stem] = event
                self._events = loaded
            result = [dict(event) for event in self._events.values()]
        # Use occurrence time, since acknowledgement changes the file mtime.
        return sorted(result, key=lambda event: event["started_at"], reverse=True)[:limit]

    def used_bytes(self):
        with self._lock:
            if self._used is None:
                self._used = self._scan_used()
            return self._used

    def _scan_used(self):
        """Bytes of stored .jpg; hidden `.<id>` temp clip dirs are not counted
        and the ones older than an hour (a crashed write) are removed."""
        clips = self.directory / "clips"
        if clips.is_dir():
            for temporary in clips.glob(".*"):
                if time.time() - temporary.stat().st_mtime > 3600:
                    shutil.rmtree(str(temporary), ignore_errors=True)
        return sum(path.stat().st_size for path in self.directory.rglob("*.jpg")
                   if not path.parent.name.startswith("."))

    def _make_room(self, size, keep=None):
        """Delete the oldest clips (never photos or records) until `size`
        bytes fit under the limit; False if they still do not fit."""
        used = self.used_bytes()
        if used + size <= self.max_storage_bytes:
            return True
        clips = self.directory / "clips"
        owners = sorted(
            (event for event in self.events(limit=None)
             if event["event_id"] != keep
             and (event.get("clip") or {}).get("status") == "captured"
             and (clips / event["event_id"]).is_dir()),
            key=lambda event: event["started_at"],
        )
        for event in owners:
            folder = clips / event["event_id"]
            used -= sum(path.stat().st_size for path in folder.glob("*.jpg"))
            shutil.rmtree(str(folder))
            self._used = used
            event["clip"] = dict(event.get("clip") or {}, status="deleted_for_space")
            self._write_event(event)
            logger.info("Security: oldest clip %s deleted for space", event["event_id"])
            if used + size <= self.max_storage_bytes:
                return True
        return False

    def add_clip(self, event_id, frames):
        """Store `frames` [(offset_s, jpeg)] as the event's clip. The slow JPEG
        writes run outside the store lock; the lock only covers bookkeeping."""
        with self._lock:
            self._prepare()
            if self.get(event_id) is None:
                return
            status = "captured"
            if not frames:
                status = "camera_unavailable"
            elif not self._make_room(sum(len(jpeg) for _, jpeg in frames), keep=event_id):
                status = "storage_full"
        folder = self.directory / "clips" / event_id
        temporary = self.directory / "clips" / ("." + event_id)
        if status == "captured":
            try:
                shutil.rmtree(str(temporary), ignore_errors=True)
                temporary.mkdir(mode=0o700, parents=True)
                for index, (_, jpeg) in enumerate(frames):
                    path = temporary / "{:04d}.jpg".format(index)
                    path.write_bytes(jpeg)
                    os.chmod(str(path), 0o600)
            except OSError:
                logger.exception("Security clip %s not written", event_id)
                shutil.rmtree(str(temporary), ignore_errors=True)
                status = "storage_full"
        with self._lock:
            event = self.get(event_id)
            if event is None:
                shutil.rmtree(str(temporary), ignore_errors=True)
                return
            if status == "captured":
                clip = {"status": status, "fps": CLIP_FPS,
                        "offsets": [offset for offset, _ in frames]}
                replaced = sum(path.stat().st_size for path in folder.glob("*.jpg"))
                shutil.rmtree(str(folder), ignore_errors=True)
                os.replace(str(temporary), str(folder))
                self._used = self.used_bytes() - replaced + sum(len(j) for _, j in frames)
            else:
                clip = {"status": status}
            event["clip"] = clip
            self._write_event(event)

    def clip_frame_path(self, event_id, index):
        event = self.get(event_id)
        if not event or (event.get("clip") or {}).get("status") != "captured":
            return None
        path = self.directory / "clips" / event_id / "{:04d}.jpg".format(index)
        return path if path.is_file() else None

    def add_photo(self, event, jpeg):
        with self._lock:
            if not self._make_room(len(jpeg)):
                event["photo_status"] = "storage_full"
            else:
                photo = self.directory / (event["event_id"] + ".jpg")
                replaced = photo.stat().st_size if photo.exists() else 0
                self._atomic(photo, jpeg)
                self._used = self.used_bytes() - replaced + len(jpeg)
                event["photo_status"] = "captured"
                event["captured_at"] = utc_now()
            self.save(event)

    def acknowledge(self, event_id):
        with self._lock:
            event = self.get(event_id)
            if event is None:
                return False
            if not event.get("acknowledged_at"):
                event["acknowledged_at"] = utc_now()
                self.save(event)
            return True

    def photo_path(self, event_id):
        event = self.get(event_id)
        if not event or event.get("photo_status") != "captured":
            return None
        path = self.directory / (event_id + ".jpg")
        return path if path.is_file() else None


class SecurityService:
    def __init__(self, camera, reader, storage_dir, enabled=False,
                 alarm_enabled=True, debounce_seconds=5, recovery_seconds=3,
                 max_storage_bytes=200 * 1024 * 1024, clock=time.monotonic):
        self.camera = camera
        self.reader = reader
        self.enabled = enabled
        self.experiment = None  # optional ExperimentMode: camera checks paused
        self.alarm_enabled = alarm_enabled
        self.store = EvidenceStore(storage_dir, max_storage_bytes)
        self.debounce_seconds = debounce_seconds
        self.recovery_seconds = recovery_seconds
        self._clock = clock
        self._queue = queue.Queue(maxsize=32)
        self._stop = threading.Event()
        self._thread = None
        self._candidate = None
        self._candidate_since = 0
        self._active = None
        self._pending_recoveries = []
        self._storage_retry = False
        self.storage_error = None
        self.condition = "disabled" if not enabled else "warming_up"
        self.detector = ObstructionDetector()
        self.clips = ClipRecorder(camera)
        self.activity = None  # optional RackActivity, sampled with the clips
        self._clip_thread = None
        self._write_queue = queue.Queue()
        self._writer = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="security", daemon=True)
        self._thread.start()
        if self.enabled:
            self._clip_thread = threading.Thread(
                target=self._run_clips, name="security-clips", daemon=True)
            self._clip_thread.start()
            self._writer = threading.Thread(
                target=self._run_writer, name="security-clip-writer", daemon=True)
            self._writer.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        if self._clip_thread:
            self._clip_thread.join(timeout=3)
            self._write_queue.put(None)  # writer drains the queue, then exits
            if self._writer:
                self._writer.join(timeout=10)
            self._store_clips(self.clips.flush())

    def _begin_clip(self, event):
        if self.enabled:
            event["clip"] = {"status": "recording"}
            self.clips.begin(event["event_id"])

    def _run_writer(self):
        while True:
            item = self._write_queue.get()
            if item is None:
                return
            self._store_clips([item])

    def _hand_over(self, done):
        """Queue finished clips for the writer so buffering never waits on disk."""
        for item in done:
            self._write_queue.put(item)

    def _store_clips(self, done):
        for event_id, frames in done:
            try:
                self.store.add_clip(event_id, frames)
            except OSError:
                logger.exception("Cannot store security clip %s", event_id)

    def _run_clips(self):
        while not self._stop.wait(1.0 / CLIP_FPS):
            try:
                self._hand_over(self.clips.tick())
            except Exception:  # thread boundary: keep buffering after a bad frame
                logger.exception("Security clip buffer failed")
            if self.activity is not None:
                try:
                    self.activity.tick()
                except Exception:  # thread boundary: a gate failure means "unknown"
                    logger.exception("Rack activity sample failed")

    def _event(self, kind, **fields):
        event = {"event_id": uuid.uuid4().hex, "kind": kind,
                 "started_at": utc_now(), "recovered_at": None,
                 "acknowledged_at": None, "photo_status": "pending"}
        event.update(fields)
        return event

    def record_tool_alarm(self, alarm):
        # Copy the latest frame at the event time; encode and disk I/O happen
        # off the reader thread. Never reopen the camera here.
        event = self._event("tool_alarm", alarm_id=str(alarm["alarm_id"]),
                            tool_id=alarm.get("tool_id"),
                            tool_name=alarm.get("tool_name"))
        self._begin_clip(event)
        try:
            frame = self.camera.read()
        except Exception:  # callback boundary: evidence must not suppress the alarm
            logger.exception("Alarm camera snapshot failed")
            frame = None
        try:
            self._queue.put_nowait((event, frame))
        except queue.Full:
            # Preserve a failure record even if camera work is saturated.
            event["photo_status"] = "queue_full"
            self.store.save(event)
            logger.warning("Security evidence queue full")

    def record_gate_hold(self, record):
        """Audit clip of a rack-gate hold (tuning): kept like an alarm clip,
        hidden from the Keamanan list. Returns the event id."""
        event = self._event("rack_gate_hold", tool_id=record.get("tool_id"),
                            photo_status="none")
        event["recovered_at"] = event["started_at"]
        self._begin_clip(event)
        self.store.save(event)
        return event["event_id"]

    def _capture(self, event, frame):
        self.store.save(event)
        if frame is None:
            event["photo_status"] = "camera_unavailable"
            self.store.save(event)
            return
        try:
            self.store.add_photo(event, encode_jpeg(frame, max_width=EVIDENCE_MAX_WIDTH))
        except Exception:  # worker boundary: an image failure must not stop monitoring
            logger.exception("Security image capture failed")
            event["photo_status"] = "capture_failed"
            self.store.save(event)

    def sample(self, now=None):
        if not self.enabled or (self.experiment and self.experiment.is_active()):
            return
        now = self._clock() if now is None else now
        status = self.camera.status()
        age = status.get("frame_age")
        if status.get("mock") or not status.get("running") or age is None or age > 3:
            frame, condition = None, "unavailable"
        else:
            frame = self.camera.read()
            condition = self.detector.condition(frame)
        if condition != self._candidate:
            self._candidate, self._candidate_since = condition, now
        threshold = self.recovery_seconds if condition == "healthy" else self.debounce_seconds
        if now - self._candidate_since < threshold:
            return
        if self.condition == condition and not self._storage_retry:
            return
        if self._active and self._active["kind"] != "camera_" + condition:
            self._active["recovered_at"] = utc_now()
            self._active["recovery_reason"] = condition
            self._pending_recoveries.append(self._active)
            self._active = None
        self.condition = condition

        # Establish the live incident and sound its alarm independently of disk
        # writes. Keep failed persistence work in memory and retry next sample.
        history_failed = False
        try:
            history = self.store.events(limit=None)
        except OSError:
            logger.exception("Cannot read camera incident history")
            history = []
            history_failed = True
            self._storage_retry = True
        new_incident = False
        if condition != "healthy" and self._active is None:
            self._active = next((event for event in history
                                 if event["kind"] == "camera_" + condition
                                 and not event.get("recovered_at")), None)
            if self._active is None:
                self._active = self._event("camera_" + condition)
                new_incident = True
                if condition == "suspected_obstruction":
                    self._begin_clip(self._active)
                if self.alarm_enabled:
                    if condition == "suspected_obstruction":
                        # Covered lens: a long run of beeps, unlike a tool alarm.
                        self.reader.beep(active=2, silent=2, times=7)
                    else:
                        self.reader.beep()
        try:
            for previous in self._pending_recoveries:
                self.store.save(previous)
            self._pending_recoveries.clear()
            # Resolve persisted incidents after restart, once a stable sample
            # confirms recovery or a different camera fault.
            for previous in history:
                if (previous["kind"].startswith("camera_")
                        and not previous.get("recovered_at")
                        and previous["kind"] != "camera_" + condition):
                    previous["recovered_at"] = utc_now()
                    previous["recovery_reason"] = condition
                    self.store.save(previous)
            if self._active and (new_incident or self._storage_retry):
                self._capture(self._active, frame)
        except OSError as error:
            logger.exception("Cannot persist camera incident; alarm remains active")
            self.storage_error = str(error)
            self._storage_retry = True
        else:
            self.storage_error = "Incident history unavailable" if history_failed else None
            self._storage_retry = history_failed

    def _run(self):
        while not self._stop.is_set() or not self._queue.empty():
            try:
                try:
                    event, frame = self._queue.get(timeout=0.5)
                except queue.Empty:
                    pass
                else:
                    self._capture(event, frame)
                if not self._stop.is_set():
                    self.sample()
            except Exception:  # background boundary: retain reconnect/monitor loop
                logger.exception("Security monitor failed")
                self._stop.wait(1)
