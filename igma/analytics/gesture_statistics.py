"""Local gesture statistics — only ever fed by real recognition events."""

from __future__ import annotations

import threading
from collections import Counter, deque


class GestureStatistics:
    def __init__(self, *, latency_window: int = 300) -> None:
        self._lock = threading.RLock()
        self.recognised: Counter[str] = Counter()
        self.rejected: Counter[str] = Counter()
        self._confidences: deque[float] = deque(maxlen=latency_window)
        self._latencies_ms: deque[float] = deque(maxlen=latency_window)
        self.context_switches = 0

    def record(self, gesture: str, accepted: bool, confidence: float | None = None) -> None:
        with self._lock:
            (self.recognised if accepted else self.rejected)[gesture] += 1
            if confidence is not None:
                self._confidences.append(min(max(confidence, 0.0), 1.0))

    def record_latency(self, milliseconds: float) -> None:
        with self._lock:
            if milliseconds >= 0:
                self._latencies_ms.append(float(milliseconds))

    def record_context_switch(self) -> None:
        with self._lock:
            self.context_switches += 1

    def summary(self) -> dict:
        with self._lock:
            total = sum(self.recognised.values())
            rejected = sum(self.rejected.values())
            return {
                "total_recognised": total,
                "total_rejected": rejected,
                "acceptance_rate": (total / (total + rejected)) if (total + rejected) else None,
                "by_gesture": dict(self.recognised.most_common()),
                "rejected_by_gesture": dict(self.rejected.most_common()),
                "average_confidence": (
                    sum(self._confidences) / len(self._confidences) if self._confidences else None
                ),
                "average_latency_ms": (
                    sum(self._latencies_ms) / len(self._latencies_ms) if self._latencies_ms else None
                ),
                "context_switches": self.context_switches,
            }
