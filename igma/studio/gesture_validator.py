"""Validation for gesture profiles and the restricted action system.

Imported profiles are untrusted input: every gesture name, action string,
shortcut, and numeric range is checked before a profile can be used. There
is deliberately no way to express arbitrary code or shell commands.
"""

from __future__ import annotations

import re

from igma.core.gesture_classifier import Gesture
from igma.interactions.keyboard_controller import is_valid_shortcut

VALID_GESTURES = {g.value for g in Gesture} - {Gesture.NONE.value}
SIMPLE_ACTIONS = {
    "mouse:move", "mouse:click", "mouse:click_drag", "mouse:right_click",
    "mouse:scroll", "system:show_desktop", "system:pause_toggle",
    "media:volume_up", "media:volume_down", "media:mute_toggle",
    "media:play_pause", "media:next_track", "media:previous_track",
    "draw:stroke", "draw:pen_toggle", "draw:cycle_tool", "draw:clear",
    "draw:undo", "draw:redo",
    "window:maximize", "window:restore", "window:snap_left", "window:snap_right",
}
_PROFILE_NAME = re.compile(r"^[A-Za-z0-9 _-]{1,40}$")


class ValidationError(ValueError):
    pass


def validate_action(action: str) -> None:
    if not isinstance(action, str) or not action:
        raise ValidationError("Action must be a non-empty string")
    if action in SIMPLE_ACTIONS:
        return
    if action.startswith("shortcut:"):
        if not is_valid_shortcut(action[len("shortcut:"):]):
            raise ValidationError(f"Invalid shortcut action: {action!r}")
        return
    if action.startswith("context:"):
        target = action[len("context:"):]
        if not _PROFILE_NAME.match(target):
            raise ValidationError(f"Invalid context target: {action!r}")
        return
    raise ValidationError(
        f"Unknown action {action!r}. Actions must come from the restricted "
        "action system; arbitrary code/commands are not allowed."
    )


def validate_profile(data: object) -> dict:
    """Validate a profile dict; returns a normalised copy or raises."""
    if not isinstance(data, dict):
        raise ValidationError("Profile must be a JSON object")
    name = data.get("name")
    if not isinstance(name, str) or not _PROFILE_NAME.match(name):
        raise ValidationError("Profile name must be 1-40 chars of letters/digits/space/_/-")
    mappings = data.get("mappings", {})
    if not isinstance(mappings, dict):
        raise ValidationError("mappings must be an object")
    clean_mappings: dict[str, str] = {}
    for gesture, action in mappings.items():
        if gesture not in VALID_GESTURES:
            raise ValidationError(f"Unknown gesture {gesture!r}")
        validate_action(action)
        clean_mappings[gesture] = action
    hold = data.get("hold_seconds", {})
    if not isinstance(hold, dict):
        raise ValidationError("hold_seconds must be an object")
    clean_hold: dict[str, float] = {}
    for action, seconds in hold.items():
        validate_action(action)
        if not isinstance(seconds, (int, float)) or not 0 <= float(seconds) <= 5:
            raise ValidationError(f"Hold for {action!r} must be 0..5 seconds")
        clean_hold[action] = float(seconds)
    cooldown = data.get("cooldown_seconds", 0.35)
    if not isinstance(cooldown, (int, float)) or not 0 <= float(cooldown) <= 5:
        raise ValidationError("cooldown_seconds must be 0..5")
    return {
        "name": name,
        "mappings": clean_mappings,
        "hold_seconds": clean_hold,
        "cooldown_seconds": float(cooldown),
    }


def find_conflicts(mappings: dict[str, str]) -> list[str]:
    """Human-readable mapping conflicts (same action on clashing gestures)."""
    conflicts: list[str] = []
    by_action: dict[str, list[str]] = {}
    for gesture, action in mappings.items():
        by_action.setdefault(action, []).append(gesture)
    # Continuous actions on multiple poses fight over the cursor/canvas.
    for action in ("mouse:move", "draw:stroke", "mouse:scroll"):
        gestures = by_action.get(action, [])
        if len(gestures) > 1:
            conflicts.append(
                f"{action} is bound to multiple gestures ({', '.join(sorted(gestures))}); "
                "only one pose should drive it."
            )
    return conflicts
