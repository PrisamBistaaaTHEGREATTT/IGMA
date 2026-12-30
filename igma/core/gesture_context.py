"""Context Engine: the same gesture means different things per mode.

Deterministic and allocation-light — no LLM anywhere near the real-time path.
Modes: desktop, presentation, drawing, media, plus user-defined profiles.
Gesture-triggered mode switches require a hold-to-confirm duration so a
passing pose cannot flip modes accidentally; manual switches (dashboard,
overlay, hotkeys) are immediate.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from enum import Enum

from igma.core.gesture_classifier import Gesture

logger = logging.getLogger(__name__)


class Mode(str, Enum):
    DESKTOP = "desktop"
    PRESENTATION = "presentation"
    DRAWING = "drawing"
    MEDIA = "media"


# Action strings use the restricted action system (see studio.gesture_validator).
DEFAULT_PROFILES: dict[str, dict[str, str]] = {
    Mode.DESKTOP.value: {
        Gesture.INDEX_POINT.value: "mouse:move",
        Gesture.PINCH.value: "mouse:click_drag",
        Gesture.TWO_FINGER.value: "mouse:scroll",
        Gesture.FIST.value: "mouse:right_click",
        Gesture.SWIPE_LEFT.value: "shortcut:alt+shift+tab",
        Gesture.SWIPE_RIGHT.value: "shortcut:alt+tab",
        Gesture.FOUR_FINGER.value: "system:show_desktop",
        Gesture.OPEN_PALM.value: "system:pause_toggle",
    },
    Mode.PRESENTATION.value: {
        Gesture.INDEX_POINT.value: "mouse:move",
        Gesture.PINCH.value: "mouse:click",
        Gesture.SWIPE_RIGHT.value: "shortcut:pagedown",
        Gesture.SWIPE_LEFT.value: "shortcut:pageup",
        Gesture.SWIPE_DOWN.value: "shortcut:b",
        Gesture.THUMBS_UP.value: "shortcut:f5",
        Gesture.OPEN_PALM.value: "context:desktop",
    },
    Mode.DRAWING.value: {
        Gesture.INDEX_POINT.value: "draw:stroke",
        Gesture.PINCH.value: "draw:pen_toggle",
        Gesture.TWO_FINGER.value: "draw:cycle_tool",
        Gesture.FIST.value: "draw:clear",
        Gesture.SWIPE_LEFT.value: "draw:undo",
        Gesture.SWIPE_RIGHT.value: "draw:redo",
        Gesture.OPEN_PALM.value: "context:desktop",
    },
    Mode.MEDIA.value: {
        Gesture.SWIPE_RIGHT.value: "shortcut:right",
        Gesture.SWIPE_LEFT.value: "shortcut:left",
        Gesture.SWIPE_UP.value: "media:volume_up",
        Gesture.SWIPE_DOWN.value: "media:volume_down",
        Gesture.OPEN_PALM.value: "media:play_pause",
        Gesture.THUMBS_UP.value: "media:next_track",
        Gesture.FIST.value: "media:mute_toggle",
        Gesture.TWO_FINGER.value: "media:previous_track",
    },
}

# Discrete actions that require the pose to be held before firing.
DEFAULT_HOLD_SECONDS: dict[str, float] = {
    "system:show_desktop": 0.8,
    "system:pause_toggle": 0.8,
    "mouse:right_click": 0.5,
    "draw:clear": 1.0,
    "context:desktop": 0.8,
    "media:play_pause": 0.6,
}

CONTINUOUS_ACTIONS = frozenset({"mouse:move", "mouse:scroll", "draw:stroke", "mouse:click_drag"})


@dataclass
class Profile:
    name: str
    mappings: dict[str, str] = field(default_factory=dict)
    hold_seconds: dict[str, float] = field(default_factory=dict)
    cooldown_seconds: float = 0.35

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "mappings": dict(self.mappings),
            "hold_seconds": dict(self.hold_seconds),
            "cooldown_seconds": self.cooldown_seconds,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Profile":
        return cls(
            name=str(data["name"]),
            mappings={str(k): str(v) for k, v in data.get("mappings", {}).items()},
            hold_seconds={str(k): float(v) for k, v in data.get("hold_seconds", {}).items()},
            cooldown_seconds=float(data.get("cooldown_seconds", 0.35)),
        )


def default_profiles() -> dict[str, Profile]:
    return {
        name: Profile(
            name=name,
            mappings=dict(mappings),
            hold_seconds=dict(DEFAULT_HOLD_SECONDS),
        )
        for name, mappings in DEFAULT_PROFILES.items()
    }


class ContextEngine:
    """Resolves gestures to actions for the active mode/profile."""

    def __init__(
        self,
        profiles: dict[str, Profile] | None = None,
        *,
        switch_hold_seconds: float = 0.8,
    ) -> None:
        self._lock = threading.RLock()
        self._profiles = profiles or default_profiles()
        self._active = Mode.DESKTOP.value
        self.switch_hold_seconds = switch_hold_seconds
        self.switch_count = 0

    @property
    def active_mode(self) -> str:
        return self._active

    @property
    def profiles(self) -> dict[str, Profile]:
        return self._profiles

    def active_profile(self) -> Profile:
        return self._profiles[self._active]

    def resolve(self, gesture: Gesture | str) -> str | None:
        name = gesture.value if isinstance(gesture, Gesture) else str(gesture)
        return self.active_profile().mappings.get(name)

    def switch(self, mode: str, *, source: str = "manual", held_seconds: float = 0.0) -> bool:
        """Switch mode. Gesture-sourced switches need hold-to-confirm."""
        with self._lock:
            if mode not in self._profiles:
                logger.warning("Unknown mode/profile %r", mode)
                return False
            if mode == self._active:
                return True
            if source == "gesture" and held_seconds < self.switch_hold_seconds:
                logger.debug("Rejected accidental switch to %s (held %.2fs)", mode, held_seconds)
                return False
            self._active = mode
            self.switch_count += 1
            logger.info("Context switched to %s via %s", mode, source)
            return True

    def add_profile(self, profile: Profile) -> None:
        with self._lock:
            self._profiles[profile.name] = profile

    def remove_profile(self, name: str) -> bool:
        with self._lock:
            if name in {m.value for m in Mode} or name not in self._profiles:
                return False  # built-in modes are not removable
            del self._profiles[name]
            if self._active == name:
                self._active = Mode.DESKTOP.value
            return True
