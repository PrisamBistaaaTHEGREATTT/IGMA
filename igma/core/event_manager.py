"""Thread-safe publish/subscribe event bus."""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from typing import Any, Callable

logger = logging.getLogger(__name__)
Handler = Callable[[str, Any], None]


class EventManager:
    """Minimal thread-safe pub/sub. Handler errors never break publishers."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event: str, handler: Handler) -> None:
        with self._lock:
            if handler not in self._handlers[event]:
                self._handlers[event].append(handler)

    def unsubscribe(self, event: str, handler: Handler) -> None:
        with self._lock:
            if handler in self._handlers.get(event, []):
                self._handlers[event].remove(handler)

    def publish(self, event: str, payload: Any = None) -> int:
        """Deliver to subscribers; returns number of handlers invoked."""
        with self._lock:
            handlers = list(self._handlers.get(event, []))
        delivered = 0
        for handler in handlers:
            try:
                handler(event, payload)
                delivered += 1
            except Exception:  # noqa: BLE001 - isolate faulty subscribers
                logger.exception("Event handler failed for %r", event)
        return delivered
