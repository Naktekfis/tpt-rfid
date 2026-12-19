"""
Camera behind a factory, like the RFID reader: OpenCVCamera for a real USB
camera, MockCamera for tests and machines without one. cv2 is imported lazily
so the app runs without OpenCV.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from .device_lock import DeviceLock

logger = logging.getLogger(__name__)

RECONNECT_INTERVAL = 3.0  # s between attempts to reopen a failed camera
MAX_FRAME_AGE = 3.0  # never serve a frozen frame as current evidence
STREAM_MAX_WIDTH = 1280  # jpeg() (live stream) scales bigger frames down


class MockCamera:
    """Cycles through frames given to set_frames(); no thread, no device."""

    def __init__(self):
        self._frames: List[Any] = []
        self._i = 0
        self._lock = threading.Lock()

    def set_frames(self, frames: List[Any]) -> None:
        with self._lock:
            self._frames = list(frames)
            self._i = 0

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def read(self):
        with self._lock:
            if not self._frames:
                return None
            frame = self._frames[self._i % len(self._frames)]
            self._i += 1
            return frame.copy()

    def read_stamped(self):
        """(frame, monotonic stamp) or (None, None); every read is a new frame."""
        frame = self.read()
        return (frame, time.monotonic()) if frame is not None else (None, None)

    def jpeg(self) -> Optional[bytes]:
        frame = self.read()
        if frame is None:
            return None
        import cv2

        ok, buf = cv2.imencode(".jpg", frame)
        return buf.tobytes() if ok else None

    def status(self) -> Dict[str, Any]:
        return {"enabled": False, "mock": True, "running": False, "has_frame": bool(self._frames)}


class OpenCVCamera:
    """Reads cv2.VideoCapture in a daemon thread and keeps the latest frame."""

    def __init__(self, index: int = 0, width: int = 640, height: int = 480):
        self.index = index
        self.width = width
        self.height = height
        self._lock = threading.Lock()
        self._frame = None
        self._frame_time = 0.0
        self._opened = False
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._device_lock = DeviceLock("camera{}".format(index))
        # Photobooth stills: request_size() asks the thread for a bigger
        # format; None = the normal width x height.
        self._want_size: Optional[Tuple[int, int]] = None
        self._applied_size: Optional[Tuple[int, int]] = None
        self._actual_size: Optional[Tuple[int, int]] = None

    def request_size(self, size: Optional[Tuple[int, int]]) -> None:
        """Ask for a capture size (e.g. the camera's largest, for a photobooth
        still); None goes back to the normal size. The camera thread applies
        it before its next read; the driver picks the nearest size it has."""
        with self._lock:
            self._want_size = tuple(size) if size else None

    def size_pending(self) -> bool:
        with self._lock:
            return self._want_size != self._applied_size

    def frame_size(self) -> Optional[Tuple[int, int]]:
        with self._lock:
            return self._actual_size

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="camera", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        self._thread = None

    def read(self):
        """Latest frame (a copy, BGR) or None."""
        with self._lock:
            if self._frame is None or time.monotonic() - self._frame_time > MAX_FRAME_AGE:
                return None
            return self._frame.copy()

    def read_stamped(self):
        """(latest frame copy, its monotonic capture time) or (None, None);
        callers judge the age themselves."""
        with self._lock:
            if self._frame is None:
                return None, None
            return self._frame.copy(), self._frame_time

    def jpeg(self) -> Optional[bytes]:
        frame = self.read()
        if frame is None:
            return None
        import cv2

        h, w = frame.shape[:2]
        if w > STREAM_MAX_WIDTH:  # a photobooth still in progress: keep the stream light
            frame = cv2.resize(frame, (STREAM_MAX_WIDTH, int(h * STREAM_MAX_WIDTH / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return buf.tobytes() if ok else None

    def status(self) -> Dict[str, Any]:
        with self._lock:
            age = time.monotonic() - self._frame_time if self._frame is not None else None
            size = self._actual_size
        return {
            "enabled": True,
            "mock": False,
            "running": bool(self._thread and self._thread.is_alive()),
            "opened": self._opened,
            "index": self.index,
            "frame_age": age,
            "frame_size": list(size) if size else None,
        }

    def _open(self):
        import cv2

        try:
            self._device_lock.acquire()
        except OSError:  # the other gunicorn worker still owns the camera
            return None
        cap = cv2.VideoCapture(self.index)
        if not cap.isOpened():
            cap.release()
            self._device_lock.release()
            return None
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        with self._lock:
            self._applied_size = None  # a reopened camera starts at the normal size
            self._actual_size = (
                int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            )
        return cap

    def _apply_size(self, cap) -> None:
        """Switch the open camera to the requested size (thread only)."""
        import cv2

        with self._lock:
            want = self._want_size
        w, h = want or (self.width, self.height)
        if want:
            # Big sizes need MJPG: raw YUYV at full size is a few fps at best on USB 2.
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        actual = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        for _ in range(3):  # frames queued at the old size, and let exposure settle
            cap.grab()
        with self._lock:
            self._applied_size = want
            self._actual_size = actual
        logger.info("Camera %s size %dx%d (asked %dx%d)", self.index, actual[0], actual[1], w, h)

    def _run(self) -> None:
        cap = None
        while not self._stop.is_set():
            if cap is None:
                try:
                    cap = self._open()
                except Exception:  # thread boundary: OpenCV can raise anything
                    logger.exception("Camera open failed")
                    cap = None
                self._opened = cap is not None
                if cap is None:
                    self._stop.wait(RECONNECT_INTERVAL)
                    continue
                logger.info("Camera %s opened", self.index)
            if self.size_pending():
                try:
                    self._apply_size(cap)
                except Exception:  # thread boundary: a driver can refuse anything
                    logger.exception("Camera size change failed")
                    with self._lock:
                        self._applied_size = self._want_size  # do not retry every frame
            try:
                ok, frame = cap.read()
            except Exception:  # thread boundary: a dying driver can raise anything
                logger.exception("Camera %s read raised", self.index)
                ok, frame = False, None
            if not ok or frame is None:
                logger.warning("Camera %s read failed, reconnecting", self.index)
                cap.release()
                self._device_lock.release()
                cap = None
                self._opened = False
                with self._lock:
                    self._frame = None
                self._stop.wait(RECONNECT_INTERVAL)
                continue
            with self._lock:
                self._frame = frame
                self._frame_time = time.monotonic()
        if cap is not None:
            cap.release()
            self._device_lock.release()
        self._opened = False


def create_camera(enabled: bool, index: int = 0, width: int = 640, height: int = 480):
    if not enabled:
        return MockCamera()
    try:
        import cv2  # noqa: F401
    except ImportError:
        logger.warning("CAMERA_ENABLED but OpenCV is not installed; using mock camera")
        return MockCamera()
    return OpenCVCamera(index, width, height)
