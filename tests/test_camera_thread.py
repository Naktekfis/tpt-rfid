"""OpenCVCamera capture thread survives a read() that raises."""

import utils.camera as camera_module
from utils.camera import OpenCVCamera


class _Lock:
    released = 0

    def release(self):
        self.released += 1


def test_read_exception_reconnects_instead_of_killing_the_thread(monkeypatch):
    cam = OpenCVCamera()
    cam._device_lock = _Lock()
    opened = []

    class Cap:
        released = False

        def read(self):
            if not opened:
                raise RuntimeError("driver died")
            cam._stop.set()
            return True, "frame"

        def release(self):
            self.released = True

    caps = []

    def fake_open():
        cap = Cap()
        caps.append(cap)
        opened.append(1) if len(caps) > 1 else None
        return cap

    cam._open = fake_open
    monkeypatch.setattr(camera_module, "RECONNECT_INTERVAL", 0)
    cam._run()
    assert len(caps) == 2 and caps[0].released
    assert cam._device_lock.released >= 1
    assert cam._frame == "frame"
