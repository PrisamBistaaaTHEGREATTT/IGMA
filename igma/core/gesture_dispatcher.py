"""Gesture dispatcher: confidence gate, hold durations, cooldowns, e-stop.

The dispatcher is the single choke point between recognition and action.
When the emergency stop is engaged every action is dropped and any active
drag is released via callback. Discrete actions fire once per pose-hold;
continuous actions (move/scroll/draw) fire every frame.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from igma.core.gesture_classifier import Gesture
from igma.core.gesture_context import CONTINUOUS_ACTIONS, ContextEngine

logger = logging.getLogger(__name__)
Executor = Callable[[str, Gesture, float], bool]


class GestureDispatcher:
    def __init__(
        self,
        context: ContextEngine,
        executor: Executor,
        *,
        min_confidence: float = 0.55,
        on_emergency_release: Callable[[], None] | None = None,
        on_event: Callable[[str, bool], None] | None = None,
    ) -> None:
        self.context = context
        self.executor = executor
        self.min_confidence = min_confidence
        self.on_emergency_release = on_emergency_release
        self.on_event = on_event  # (gesture_name, accepted) for analytics
        self._lock = threading.RLock()
        self._emergency = False
        self._current: Gesture = Gesture.NONE
        self._current_since = 0.0
        self._fired_for_hold = False
        self._last_fired: dict[str, float] = {}

    # -- emergency stop -------------------------------------------------
    @property
    def emergency_stopped(self) -> bool:
        return self._emergency

    def emergency_stop(self) -> None:
        with self._lock:
            if not self._emergency:
                self._emergency = True
                logger.warning("Emergency stop engaged; gesture actions disabled")
                if self.on_emergency_release:
                    try:
                        self.on_emergency_release()
                    except Exception:  # noqa: BLE001
                        logger.exception("Emergency release callback failed")

    def reactivate(self) -> None:
        with self._lock:
            self._emergency = False
            self._current = Gesture.NONE
            self._fired_for_hold = False
            logger.info("Gesture control reactivated")

    # -- main entry -----------------------------------------------------
    def process(
        self,
        gesture: Gesture,
        confidence: float,
        timestamp: float | None = None,
    ) -> str | None:
        """Process one recognised gesture; returns the executed action or None."""
        now = time.monotonic() if timestamp is None else timestamp
        with self._lock:
            if gesture != self._current:
                self._current = gesture
                self._current_since = now
                self._fired_for_hold = False
            held = now - self._current_since

            if self._emergency:
                self._report(gesture, False)
                return None
            if gesture is Gesture.NONE or confidence < self.min_confidence:
                self._report(gesture, False)
                return None
            action = self.context.resolve(gesture)
            if action is None:
                self._report(gesture, False)
                return None

            profile = self.context.active_profile()
            hold_required = profile.hold_seconds.get(action, 0.0)
            if held < hold_required:
                return None
            if action not in CONTINUOUS_ACTIONS:
                if self._fired_for_hold:
                    return None
                last = self._last_fired.get(action, -1e9)
                if now - last < profile.cooldown_seconds:
                    self._report(gesture, False)
                    return None

            # Context switches are handled here so hold-to-confirm applies.
            if action.startswith("context:"):
                target = action.split(":", 1)[1]
                if not self.context.switch(target, source="gesture", held_seconds=held):
                    return None

            ok = bool(self.executor(action, gesture, confidence))
            if ok:
                self._fired_for_hold = True
                self._last_fired[action] = now
            self._report(gesture, ok)
            return action if ok else None

    def _report(self, gesture: Gesture, accepted: bool) -> None:
        if self.on_event and gesture is not Gesture.NONE:
            try:
                self.on_event(gesture.value, accepted)
            except Exception:  # noqa: BLE001
                logger.exception("Analytics callback failed")
