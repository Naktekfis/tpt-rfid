"""
Experiment mode: tool presence handling paused for UHF measurements.

While active, ToolPresenceService ignores inventory rounds (no alarms, no
borrow/return inference) and the station refuses new sessions. It ends by
itself after the chosen time; the presence service then starts over as after
a restart.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)

DEFAULT_MINUTES = 120
MAX_MINUTES = 12 * 60


class ExperimentMode:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._until: Optional[float] = None

    def activate(self, minutes: float = DEFAULT_MINUTES) -> None:
        if not 0 < minutes <= MAX_MINUTES:
            raise ValueError("minutes out of range")
        with self._lock:
            self._until = self._clock() + minutes * 60
        logger.warning(
            "Experiment mode on for %s min: presence handling paused", minutes
        )

    def deactivate(self) -> None:
        with self._lock:
            was_on = self._until is not None and self._clock() < self._until
            self._until = None
        if was_on:
            logger.warning("Experiment mode off")

    def remaining(self) -> Optional[float]:
        """Seconds left, or None when not active (also once expired)."""
        with self._lock:
            if self._until is None:
                return None
            left = self._until - self._clock()
            if left <= 0:
                self._until = None
                logger.warning("Experiment mode expired")
                return None
            return left

    def is_active(self) -> bool:
        return self.remaining() is not None
