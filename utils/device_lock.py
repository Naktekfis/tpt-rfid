"""Cross-process device ownership.

A gunicorn HUP starts the new worker before the old one exits; for those
seconds both processes polled the PN532 and hung the I2C bus until a power
cycle. The kernel drops an flock when its holder exits, crash included.
"""

from __future__ import annotations

import fcntl
import os
import tempfile
from typing import Optional


class DeviceLock:
    def __init__(self, name: str, directory: Optional[str] = None):
        self.path = os.path.join(
            directory or os.environ.get("TPT_RFID_LOCK_DIR") or tempfile.gettempdir(),
            "tpt-rfid-{}.lock".format(name),
        )
        self._fd: Optional[int] = None

    def acquire(self) -> None:
        """Raises BlockingIOError (an OSError) while another holder has it."""
        if self._fd is not None:
            return
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise
        self._fd = fd

    def release(self) -> None:
        if self._fd is not None:
            os.close(self._fd)  # closing the descriptor drops the flock
            self._fd = None
