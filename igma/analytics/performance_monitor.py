"""FPS / CPU / memory monitoring (psutil optional, stdlib fallback)."""

from __future__ import annotations

import os
import time
from collections import deque


class PerformanceMonitor:
    def __init__(self, *, window: int = 120) -> None:
        self._frame_times: deque[float] = deque(maxlen=window)
        self._psutil = None
        try:
            import psutil  # type: ignore

            self._psutil = psutil
            self._process = psutil.Process(os.getpid())
            self._process.cpu_percent(interval=None)  # prime the sampler
        except ImportError:
            self._process = None

    def record_frame(self, timestamp: float | None = None) -> None:
        self._frame_times.append(time.monotonic() if timestamp is None else timestamp)

    @property
    def fps(self) -> float | None:
        if len(self._frame_times) < 2:
            return None
        span = self._frame_times[-1] - self._frame_times[0]
        if span <= 0:
            return None
        return (len(self._frame_times) - 1) / span

    def cpu_percent(self) -> float | None:
        if self._process is not None:
            return float(self._process.cpu_percent(interval=None))
        return None  # honest: unavailable without psutil

    def memory_mb(self) -> float | None:
        if self._process is not None:
            return self._process.memory_info().rss / (1024 * 1024)
        try:
            import resource

            # ru_maxrss is KiB on Linux, bytes on macOS.
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            return rss / 1024 if rss > 10_000 else float(rss)
        except Exception:  # noqa: BLE001
            return None

    def snapshot(self) -> dict:
        return {"fps": self.fps, "cpu_percent": self.cpu_percent(), "memory_mb": self.memory_mb()}
