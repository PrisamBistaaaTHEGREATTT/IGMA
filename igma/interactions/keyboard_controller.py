"""Validated keyboard shortcuts — a restricted action system.

User profiles may only name whitelisted keys; arbitrary code or shell
commands are impossible by construction.
"""

from __future__ import annotations

import logging
import re
from typing import Callable

logger = logging.getLogger(__name__)

MODIFIERS = {"ctrl", "alt", "shift", "win", "cmd"}
NAMED_KEYS = {
    "tab", "enter", "esc", "escape", "space", "backspace", "delete", "insert",
    "home", "end", "pageup", "pagedown", "up", "down", "left", "right",
    "volumemute", "volumeup", "volumedown", "playpause", "nexttrack",
    "prevtrack", "stop", "printscreen", "capslock",
    *(f"f{i}" for i in range(1, 13)),
}
_SINGLE = re.compile(r"^[a-z0-9]$")


class ShortcutError(ValueError):
    pass


def parse_shortcut(text: str) -> tuple[str, ...]:
    """Parse 'alt+shift+tab' → ('alt', 'shift', 'tab'); raises ShortcutError."""
    if not isinstance(text, str) or not text.strip():
        raise ShortcutError("Shortcut must be a non-empty string")
    parts = [p.strip().lower() for p in text.split("+")]
    if any(not p for p in parts):
        raise ShortcutError(f"Malformed shortcut: {text!r}")
    if len(set(parts)) != len(parts):
        raise ShortcutError(f"Duplicate key in shortcut: {text!r}")
    keys = parts[-1]
    modifiers = parts[:-1]
    for mod in modifiers:
        if mod not in MODIFIERS:
            raise ShortcutError(f"Unknown modifier {mod!r} in {text!r}")
    if not (_SINGLE.match(keys) or keys in NAMED_KEYS):
        raise ShortcutError(f"Unknown key {keys!r} in {text!r}")
    return (*modifiers, keys)


def is_valid_shortcut(text: str) -> bool:
    try:
        parse_shortcut(text)
        return True
    except ShortcutError:
        return False


class KeyboardController:
    """Executes validated shortcuts via PyAutoGUI (lazy) or an injected fn."""

    def __init__(self, press_fn: Callable[[tuple[str, ...]], None] | None = None) -> None:
        self._press_fn = press_fn
        self._gui = None

    def _press(self, keys: tuple[str, ...]) -> None:
        if self._press_fn is not None:
            self._press_fn(keys)
            return
        if self._gui is None:
            try:
                import pyautogui  # type: ignore
            except ImportError as exc:
                raise RuntimeError(
                    "PyAutoGUI not installed. Run: pip install -r requirements.txt"
                ) from exc
            self._gui = pyautogui
        mapped = tuple("win" if k == "cmd" else k for k in keys)
        if len(mapped) == 1:
            self._gui.press(mapped[0])
        else:
            self._gui.hotkey(*mapped)

    def execute(self, shortcut: str) -> bool:
        keys = parse_shortcut(shortcut)  # raises on invalid input
        try:
            self._press(keys)
            return True
        except Exception:  # noqa: BLE001
            logger.exception("Failed to execute shortcut %r", shortcut)
            return False

    def press_key(self, key: str) -> bool:
        return self.execute(key)
