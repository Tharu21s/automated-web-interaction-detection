"""Privacy-preserving, bounded in-process sliding-window rate limiters.

Deployment boundary:
    State is strictly process-local (single PDP worker). Multi-worker or
    multi-replica deployments require a shared atomic backend (e.g., Redis).
"""

import math
import threading
import time
from collections import deque


def check_sliding_window(
    timestamps: list[float],
    now: float,
    window_seconds: float,
    limit: int,
    *,
    record: bool = True,
) -> tuple[bool, int, list[float]]:
    """Evaluate a bounded sliding window over monotonic timestamps.

    Returns ``(allowed, retry_after_seconds, updated_timestamps)``.
    """
    cutoff = now - window_seconds
    pruned = [t for t in timestamps if t > cutoff]
    if len(pruned) >= limit:
        oldest = pruned[0]
        retry_after = max(1, math.ceil((oldest + window_seconds) - now))
        return False, retry_after, pruned[-limit:]
    if record:
        pruned.append(now)
    return True, 0, pruned[-limit:]


class GlobalSlidingWindowLimiter:
    """Thread-safe, O(limit)-bounded global sliding-window limiter (zero PII)."""

    def __init__(self, limit: int, window_seconds: float) -> None:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")
        self.limit = limit
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._events: deque[float] = deque(maxlen=limit)

    def allow(self, now: float | None = None) -> tuple[bool, int]:
        """Attempt to consume one slot; returns ``(allowed, retry_after_seconds)``."""
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        with self._lock:
            while self._events and self._events[0] <= cutoff:
                self._events.popleft()
            if len(self._events) >= self.limit:
                retry_after = max(1, math.ceil((self._events[0] + self.window_seconds) - ts))
                return False, retry_after
            self._events.append(ts)
            return True, 0
