"""
Photobooth for visitors (Lainnya ▸ Photobooth): the admin opens booth mode on
the station screen; for each of N shots the visitor presses the button, a
3-2-1 countdown runs and the station camera takes the shot. The shots are
composed into a 1080×1920 strip under one of the PNG overlays in
static/photobooth/overlays and also kept plain (no overlay, not mirrored,
at the camera's largest size: it switches up for each countdown only). The set is kept
on disk under an unguessable token; the visitor scans a QR to /pb/<token>
and downloads the strip and the plain shots. No name, email or other personal data.

Overlay file names carry the layout: <theme>_<n>-photos_band-<band>.png. The
photo slots are the fully transparent rectangles of the overlay, found from
its alpha channel, so a new overlay needs no code change.

Like utils/photo_capture.py the shots never come from the browser: the
capture runs in a server thread on the station camera and the browser only
polls its state. cv2/numpy are imported lazily so the app runs without them.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

LAYOUT_RE = re.compile(r"^(?P<theme>[a-z0-9-]+)_(?P<count>[2-4])-photos_band-(?P<band>top|middle|bottom)$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
STRIP_SIZE = (1080, 1920)  # w, h of every overlay

Box = Tuple[int, int, int, int]  # x, y, w, h


# ---------- Layouts ----------


@dataclass(frozen=True)
class Layout:
    id: str  # file stem, e.g. "midnight-gold_3-photos_band-bottom"
    theme: str
    count: int
    band: str
    path: str  # absolute PNG path
    url: str  # path under /static

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "theme": self.theme, "count": self.count, "band": self.band, "url": self.url}


def list_layouts(overlay_dir: str, static_prefix: str = "/static/photobooth/overlays") -> Dict[str, Layout]:
    """Every overlay whose name matches the pattern, by id. Only these ids are
    accepted from a client, so a request never turns into a file path."""
    layouts: Dict[str, Layout] = {}
    if not os.path.isdir(overlay_dir):
        return layouts
    for theme_dir in sorted(os.listdir(overlay_dir)):
        full_dir = os.path.join(overlay_dir, theme_dir)
        if not os.path.isdir(full_dir):
            continue
        for name in sorted(os.listdir(full_dir)):
            stem, ext = os.path.splitext(name)
            m = LAYOUT_RE.match(stem)
            if ext.lower() != ".png" or not m:
                continue
            layouts[stem] = Layout(
                id=stem,
                theme=m.group("theme"),
                count=int(m.group("count")),
                band=m.group("band"),
                path=os.path.join(full_dir, name),
                url="{}/{}/{}".format(static_prefix, theme_dir, name),
            )
    return layouts


def slot_boxes(alpha) -> List[Box]:
    """Transparent rectangles (alpha == 0) of an overlay in reading order
    (rows top to bottom, then left to right), so stacks and grids both work.

    Rows that hold transparent pixels form bands; within a band, runs of
    transparent columns are the slots. Runs under 40 px either way are
    ignored (stray anti-aliasing)."""
    import numpy as np

    def runs(indices):
        if indices.size == 0:
            return []
        breaks = np.flatnonzero(np.diff(indices) > 1)
        starts = np.concatenate(([indices[0]], indices[breaks + 1]))
        ends = np.concatenate((indices[breaks], [indices[-1]]))
        return [(int(a), int(b)) for a, b in zip(starts, ends) if b - a + 1 >= 40]

    clear = alpha == 0
    boxes: List[Box] = []
    for y0, y1 in runs(np.flatnonzero(clear.any(axis=1))):
        for x0, x1 in runs(np.flatnonzero(clear[y0 : y1 + 1].any(axis=0))):
            boxes.append((x0, y0, x1 - x0 + 1, y1 - y0 + 1))
    return boxes


class OverlayCache:
    """Decoded overlay (BGRA) and its slots, read once per file."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: Dict[str, Tuple[Any, List[Box]]] = {}

    def get(self, path: str):
        with self._lock:
            item = self._items.get(path)
        if item is not None:
            return item
        import cv2

        rgba = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if rgba is None or rgba.ndim != 3 or rgba.shape[2] != 4:
            raise ValueError("Overlay tidak terbaca: {}".format(os.path.basename(path)))
        item = (rgba, slot_boxes(rgba[:, :, 3]))
        with self._lock:
            self._items[path] = item
        return item


def cover_crop(frame, width: int, height: int):
    """Center crop of frame to the width:height ratio."""
    fh, fw = frame.shape[:2]
    target = width / float(height)
    if fw / float(fh) > target:
        cw = int(round(fh * target))
        x = (fw - cw) // 2
        return frame[:, x : x + cw]
    ch = int(round(fw / target))
    y = (fh - ch) // 2
    return frame[y : y + ch, :]


def compose(frames: List[Any], overlay_rgba, boxes: List[Box], mirror: bool = True, quality: int = 90) -> bytes:
    """JPEG of the strip: each frame cover-cropped into its slot (mirrored like
    the preview), the overlay alpha-blended on top."""
    import cv2
    import numpy as np

    if len(frames) != len(boxes):
        raise ValueError("{} foto untuk {} slot".format(len(frames), len(boxes)))
    h, w = overlay_rgba.shape[:2]
    canvas = np.full((h, w, 3), 255, dtype=np.uint8)
    for frame, (x, y, bw, bh) in zip(frames, boxes):
        crop = cover_crop(frame, bw, bh)
        if mirror:
            crop = cv2.flip(crop, 1)
        canvas[y : y + bh, x : x + bw] = cv2.resize(crop, (bw, bh), interpolation=cv2.INTER_CUBIC)
    alpha = overlay_rgba[:, :, 3:4].astype(np.float32) / 255.0
    out = overlay_rgba[:, :, :3].astype(np.float32) * alpha + canvas.astype(np.float32) * (1.0 - alpha)
    ok, buf = cv2.imencode(".jpg", out.astype(np.uint8), [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return buf.tobytes()


PLAIN_MAX_SIDE = 2560
THUMB_MAX_SIDE = 480
THUMB_OFFSET = 50  # thumbnail of plain i is stored at index THUMB_OFFSET + i


def thumb_jpeg(frame) -> bytes:
    """Small copy of a plain shot for the download page."""
    return plain_jpeg(frame, quality=80, max_side=THUMB_MAX_SIDE)


def plain_jpeg(frame, mirror: bool = False, quality: int = 85, max_side: int = PLAIN_MAX_SIDE) -> bytes:
    """One shot as taken, without the overlay: the whole camera frame (long
    side capped at max_side, never upscaled), not mirrored, so text in the
    background reads the right way round."""
    import cv2

    if mirror:
        frame = cv2.flip(frame, 1)
    h, w = frame.shape[:2]
    if max(h, w) > max_side:
        k = max_side / float(max(h, w))
        frame = cv2.resize(frame, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return buf.tobytes()


# ---------- Storage ----------


class PhotoboothStore:
    """One set per token: the strip <token>.jpg and the plain shots
    <token>.1.jpg … <token>.N.jpg (tokens never hold a dot), N ≤ 49, and their
    thumbnails at <token>.51.jpg … (index 50 + n). A set is kept
    ttl_days (0 = no expiry); the oldest sets go first when the folder passes max_bytes."""

    def __init__(self, directory: str, ttl_days: float = 0.0, max_bytes: int = 1024**3, clock: Callable[[], float] = time.time):
        self.directory = directory
        self.ttl = ttl_days * 86400.0
        self.max_bytes = max_bytes
        self._clock = clock
        self._lock = threading.Lock()

    def _path(self, token: str, index: int = 0) -> Optional[str]:
        if not TOKEN_RE.match(token or "") or not 0 <= index <= 99:
            return None
        name = token + (".{}".format(index) if index else "") + ".jpg"
        return os.path.join(self.directory, name)

    @staticmethod
    def _write(path: str, data: bytes) -> None:
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)

    def save(self, strip: bytes, plains: Optional[List[bytes]] = None, thumbs: Optional[List[bytes]] = None) -> str:
        token = secrets.token_urlsafe(16)
        os.makedirs(self.directory, exist_ok=True)
        for i, data in enumerate(thumbs or [], start=1):
            self._write(self._path(token, THUMB_OFFSET + i), data)
        for i, data in enumerate(plains or [], start=1):  # the strip last: it marks the set complete
            self._write(self._path(token, i), data)
        self._write(self._path(token), strip)
        self.purge()
        return token

    def get(self, token: str, index: int = 0) -> Optional[str]:
        """Path of the strip (index 0) or plain shot `index` of a set that
        exists and has not expired, else None."""
        strip = self._path(token)
        path = self._path(token, index)
        if strip is None or path is None:
            return None
        try:
            mtime = os.path.getmtime(strip)
        except OSError:
            return None
        if (self.ttl > 0 and self._clock() - mtime > self.ttl) or not os.path.isfile(path):
            return None
        return path

    def plain_count(self, token: str) -> int:
        n = 0
        while n < THUMB_OFFSET - 1 and self.get(token, n + 1):
            n += 1
        return n

    def delete(self, token: str) -> bool:
        if self._path(token) is None:
            return False
        removed = False
        for index in range(0, 100):
            try:
                os.remove(self._path(token, index))
                removed = True
            except FileNotFoundError:
                pass
        return removed

    def purge(self) -> None:
        with self._lock:
            try:
                listing = os.listdir(self.directory)
            except FileNotFoundError:
                return
            names = [n for n in listing if n.endswith(".jpg")]
            for name in listing:  # orphans of a save that died half-way
                path = os.path.join(self.directory, name)
                try:
                    if name.endswith(".jpg.tmp") and self._clock() - os.stat(path).st_mtime > 3600:
                        self._remove(path)
                except OSError:
                    continue
            sets: Dict[str, List[Tuple[float, int, str]]] = {}
            for name in names:
                path = os.path.join(self.directory, name)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                sets.setdefault(name.split(".", 1)[0], []).append((st.st_mtime, st.st_size, path))
            now = self._clock()
            alive = []
            for files in sets.values():
                newest = max(m for m, _, _ in files)
                if self.ttl > 0 and now - newest > self.ttl:
                    for _, _, path in files:
                        self._remove(path)
                else:
                    alive.append((newest, sum(s for _, s, _ in files), files))
            total = sum(size for _, size, _ in alive)
            dropped = 0
            for _, size, files in sorted(alive, key=lambda a: a[0]):
                if total <= self.max_bytes:
                    break
                for _, _, path in files:
                    self._remove(path)
                total -= size
                dropped += 1
            if dropped:
                logger.warning("Photobooth: storage over %d bytes, removed %d set(s) before their TTL", self.max_bytes, dropped)

    @staticmethod
    def _remove(path: str) -> None:
        try:
            os.remove(path)
        except OSError:
            logger.warning("Photobooth: cannot remove %s", path)


# ---------- Capture ----------


@dataclass
class BoothSettings:
    countdown: int = 3  # 3-2-1 after each press, one second each
    # Asked of the camera during each countdown; the driver gives its nearest
    # (for most webcams: largest) size. None = shoot at the normal size.
    still_size: Optional[Tuple[int, int]] = (3840, 2160)
    size_wait: float = 4.0  # longest wait for the camera to switch size
    shot_timeout: float = 120.0  # no press for the next shot this long: give up
    frame_wait: float = 3.0  # give up when the camera sends nothing this long
    expires: float = 600.0  # a finished capture is forgotten after this


@dataclass
class BoothCapture:
    token: str
    layout: Layout
    started: float
    state: str = "running"  # running | ready | failed
    phase: str = "waiting"  # waiting (for the press) | countdown | composing
    shot: int = 0  # shots taken so far
    countdown: Optional[int] = None
    error: Optional[str] = None
    photo_token: Optional[str] = None
    finished_at: float = 0.0
    flash_seq: int = 0  # bumps on every shot, the page flashes on change
    frames: List[Any] = field(default_factory=list, repr=False)
    trigger: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "token": self.token,
            "state": self.state,
            "phase": self.phase,
            "shot": self.shot,
            "total": self.layout.count,
            "countdown": self.countdown,
            "flash": self.flash_seq,
            "error": self.error,
            "photo_token": self.photo_token,
        }


class PhotoboothError(RuntimeError):
    pass


class Photobooth:
    """One capture at a time on the station camera; the newest start wins.
    Each shot waits for a press (shoot()), then counts down and grabs a frame."""

    def __init__(
        self,
        camera,
        store: PhotoboothStore,
        layouts: Dict[str, Layout],
        overlays: Optional[OverlayCache] = None,
        compose_fn: Callable[..., bytes] = compose,
        plain_fn: Callable[[Any], bytes] = plain_jpeg,
        thumb_fn: Callable[[Any], bytes] = thumb_jpeg,
        beep: Optional[Callable[..., None]] = None,
        settings: Optional[BoothSettings] = None,
        unavailable: Optional[str] = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        threaded: bool = True,
    ):
        self.camera = camera
        self.store = store
        self.layouts = layouts
        self.overlays = overlays or OverlayCache()
        self.settings = settings or BoothSettings()
        self.unavailable = unavailable
        self._compose = compose_fn
        self._plain = plain_fn
        self._thumb = thumb_fn
        self._beep = beep
        self._clock = clock
        self._sleep = sleep
        self._threaded = threaded
        self._lock = threading.Lock()
        self._captures: Dict[str, BoothCapture] = {}
        self._running: Optional[BoothCapture] = None

    @property
    def available(self) -> bool:
        return self.unavailable is None

    def layout_slots(self, layout_id: str) -> Optional[List[Box]]:
        layout = self.layouts.get(layout_id)
        if layout is None:
            return None
        return self.overlays.get(layout.path)[1]

    def start(self, layout_id: str, shoot: bool = False) -> BoothCapture:
        """A new capture waiting for its first press; shoot=True presses at once."""
        if not self.available:
            raise PhotoboothError(self.unavailable)
        layout = self.layouts.get(layout_id)
        if layout is None:
            raise PhotoboothError("Layout tidak dikenal.")
        now = self._clock()
        capture = BoothCapture(token=secrets.token_urlsafe(16), layout=layout, started=now)
        if shoot:
            capture.trigger.set()
        with self._lock:
            if self._running is not None:
                self._finish(self._running, "failed", "Dibatalkan.")
            self._running = capture
            self._captures[capture.token] = capture
            self._expire(now)
        if self._threaded:
            threading.Thread(target=self._run, args=(capture,), name="photobooth", daemon=True).start()
        else:
            self._run(capture)
        return capture

    def shoot(self, token: str) -> BoothCapture:
        """The press for the next shot: its countdown starts now."""
        c = self.get(token)
        if c is None or c.state != "running":
            raise PhotoboothError("Sesi foto tidak aktif.")
        if c.phase != "waiting":
            raise PhotoboothError("Tunggu hitungan selesai.")
        c.trigger.set()
        return c

    def get(self, token: str) -> Optional[BoothCapture]:
        with self._lock:
            return self._captures.get(token)

    def cancel(self, token: str) -> None:
        with self._lock:
            c = self._captures.pop(token, None)
            if c is not None:
                self._finish(c, "failed", "Dibatalkan.")
                c.trigger.set()  # wake the loop so it ends

    # ---------- Capture loop ----------

    def _run(self, c: BoothCapture) -> None:
        s = self.settings
        try:
            for i in range(c.layout.count):
                c.phase = "waiting"
                if not self._wait_press(c):
                    return
                c.phase = "countdown"
                self._camera_size(s.still_size)  # switches while the count runs
                for n in range(s.countdown, 0, -1):
                    c.countdown = n
                    self._buzz(active=2, silent=1, times=1)
                    if not self._wait(c, 1.0):
                        return
                c.countdown = None
                frame = self._grab()
                if self._running is c:  # a newer capture owns the camera size
                    self._camera_size(None)
                if frame is None:
                    self._finish(c, "failed", "Kamera tidak mengirim gambar.")
                    return
                c.frames.append(frame)
                c.shot = i + 1
                c.flash_seq += 1
                self._buzz(active=6, silent=1, times=1)
            c.phase = "composing"
            rgba, boxes = self.overlays.get(c.layout.path)
            strip = self._compose(c.frames, rgba, boxes)
            plains = [self._plain(f) for f in c.frames]
            thumbs = [self._thumb(f) for f in c.frames]
            if c.state != "running":
                return
            c.photo_token = self.store.save(strip, plains, thumbs)
            c.frames = []
            self._finish(c, "ready", None)
            logger.info("Photobooth strip ready (%s)", c.layout.id)
        except Exception:  # thread boundary: OpenCV and disk can raise anything
            logger.exception("Photobooth capture failed")
            self._finish(c, "failed", "Terjadi kesalahan. Ulangi.")
        finally:
            if self._running in (c, None):  # a newer capture owns the camera size
                self._camera_size(None)

    def _camera_size(self, size) -> None:
        request = getattr(self.camera, "request_size", None)  # MockCamera has none
        if request is not None and (size is not None or self.settings.still_size is not None):
            request(size)

    def _wait_press(self, c: BoothCapture) -> bool:
        """Wait for shoot(); False when cancelled or nobody pressed in time."""
        end = self._clock() + self.settings.shot_timeout
        while c.state == "running":
            if c.trigger.is_set():
                c.trigger.clear()
                return c.state == "running"
            if self._clock() >= end:
                self._finish(c, "failed", "Waktu habis. Mulai lagi.")
                return False
            if self._threaded:
                c.trigger.wait(min(0.2, max(0.0, end - self._clock())))
            else:
                self._sleep(0.2)
        return False

    def _grab(self):
        """The shot: a frame taken after the camera reached the still size
        (when it switches sizes), else the latest frame."""
        pending = getattr(self.camera, "size_pending", None)
        if pending is not None and self.settings.still_size is not None:
            end = self._clock() + self.settings.size_wait
            while pending() and self._clock() < end:
                self._sleep(0.05)
        read_stamped = getattr(self.camera, "read_stamped", None)
        after = time.monotonic() if pending is not None and read_stamped is not None else None
        deadline = self._clock() + self.settings.frame_wait
        while True:
            if after is not None:
                frame, stamp = read_stamped()
                if frame is not None and stamp is not None and stamp < after:
                    frame = None  # still the frame from before the switch
            else:
                frame = self.camera.read()
            if frame is not None:
                return frame
            if self._clock() >= deadline or not self._threaded:
                return None
            self._sleep(0.05)

    def _wait(self, c: BoothCapture, seconds: float) -> bool:
        """Sleep in small steps; False once the capture was cancelled."""
        end = self._clock() + seconds
        while c.state == "running":
            left = end - self._clock()
            if left <= 0:
                return True
            self._sleep(min(0.1, left))
        return False

    def _finish(self, c: BoothCapture, state: str, error: Optional[str]) -> None:
        if c.state != "running":
            return
        c.state = state
        c.error = error
        c.countdown = None
        c.finished_at = self._clock()
        if state != "ready":
            c.frames = []
        if self._running is c:
            self._running = None

    def _buzz(self, **pattern) -> None:
        if self._beep is None:
            return
        try:
            self._beep(**pattern)
        except Exception:  # a buzzer fault must not end the capture
            logger.exception("Photobooth beep failed")

    def _expire(self, now: float) -> None:
        for token, c in list(self._captures.items()):
            if c.state != "running" and now - c.finished_at > self.settings.expires:
                del self._captures[token]


def build_photobooth(app, camera, beep=None) -> Photobooth:
    cfg = app.config
    overlay_dir = os.path.join(app.static_folder, "photobooth", "overlays")
    store = PhotoboothStore(
        cfg.get("PHOTOBOOTH_DIR") or os.path.join(app.instance_path, "photobooth"),
        ttl_days=float(cfg.get("PHOTOBOOTH_TTL_DAYS", 0)),
        max_bytes=int(cfg.get("PHOTOBOOTH_MAX_STORAGE_BYTES", 1024**3)),
    )
    unavailable = None
    try:
        import cv2  # noqa: F401
    except ImportError:
        unavailable = "OpenCV belum terpasang (requirements-cv.txt)."
    if unavailable is None and not cfg.get("CAMERA_ENABLED", False):
        unavailable = "Kamera tidak aktif."
    return Photobooth(
        camera,
        store,
        list_layouts(overlay_dir),
        beep=beep,
        settings=BoothSettings(
            countdown=max(1, int(cfg.get("PHOTOBOOTH_COUNTDOWN", 3))),
            still_size=_still_size(cfg),
        ),
        unavailable=unavailable,
    )


def _still_size(cfg) -> Optional[Tuple[int, int]]:
    w = int(cfg.get("PHOTOBOOTH_STILL_WIDTH", 3840))
    h = int(cfg.get("PHOTOBOOTH_STILL_HEIGHT", 2160))
    return (w, h) if w > 0 and h > 0 else None
