from __future__ import annotations

import pytest

from utils.device_lock import DeviceLock


def test_second_holder_is_refused_until_release(tmp_path):
    first, second = DeviceLock("nfc", str(tmp_path)), DeviceLock("nfc", str(tmp_path))
    first.acquire()
    first.acquire()  # idempotent for the holder
    with pytest.raises(BlockingIOError):
        second.acquire()
    first.release()
    second.acquire()
    second.release()
