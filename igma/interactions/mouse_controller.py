"""Mouse control: frame→screen mapping, smoothing, dead zone, pinch drag.

Pure logic lives in CursorMapper / PinchStateMachine and is fully testable;
the OS backend (PyAutoGUI) is lazy and injectable.
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)


class MouseBackend(Protocol):
    def move_to(self, x: int, y: int) -> None: ...
    def click(self, button: str = "left") -> None: ...
    def mouse_down(self, button: str = "left") -> None: ...
    def mouse_up(self, button: str = "left") -> None: ...
    def scroll(self, amount: int) -> None: ...
    def screen_size(self) -> tuple[int, int]: ...


class PyAutoGuiBackend:
    """Real OS mouse via PyAutoGUI (imported lazily on first use)."""

    def __init__(self) -> None:
        self._gui = None

    def _ensure(self):
        if self._gui is None:
            try:
                import pyautogui  # type: ignore
            except ImportError as exc:
                raise RuntimeError(
                    "PyAutoGUI not installed. Run: pip install -r requirements.txt"
                ) from exc
            pyautogui.FAILSAFE = True  # slam cursor to a corner to abort
            pyautogui.PAUSE = 0
            self._gui = pyautogui
        return self._gui

    def move_to(self, x: int, y: int) -> None:
        self._ensure().moveTo(x, y)

    def click(self, button: str = "left") -> None:
        self._ensure().click(button=button)

    def mouse_down(self, button: str = "left") -> None:
        self._ensure().mouseDown(button=button)

    def mouse_up(self, button: str = "left") -> None:
        self._ensure().mouseUp(button=button)

    def scroll(self, amount: int) -> None:
        self._ensure().scroll(amount)

    def screen_size(self) -> tuple[int, int]:
        size = self._ensure().size()
        return int(size.width), int(size.height)


@dataclass
class CursorMapper:
    """Maps normalised camera coords inside an active region to screen pixels.

    EMA smoothing + dead zone suppress jitter; sensitivity scales travel.
    """

    screen_width: int = 1920
    screen_height: int = 1080
    active_left: float = 0.15
    active_top: float = 0.15
    active_right: float = 0.85
    active_bottom: float = 0.85
    sensitivity: float = 1.0
    smoothing: float = 0.35  # EMA alpha for the new sample
    dead_zone_px: float = 2.0
    _x: float | None = None
    _y: float | None = None

    def map(self, nx: float, ny: float) -> tuple[int, int]:
        span_x = max(self.active_right - self.active_left, 1e-6)
        span_y = max(self.active_bottom - self.active_top, 1e-6)
        rel_x = min(max((nx - self.active_left) / span_x, 0.0), 1.0)
        rel_y = min(max((ny - self.active_top) / span_y, 0.0), 1.0)
        # Sensitivity expands travel around the centre.
        rel_x = min(max(0.5 + (rel_x - 0.5) * self.sensitivity, 0.0), 1.0)
        rel_y = min(max(0.5 + (rel_y - 0.5) * self.sensitivity, 0.0), 1.0)
        target_x = rel_x * (self.screen_width - 1)
        target_y = rel_y * (self.screen_height - 1)
        if self._x is None or self._y is None:
            self._x, self._y = target_x, target_y
        else:
            alpha = min(max(self.smoothing, 0.01), 1.0)
            new_x = self._x + (target_x - self._x) * alpha
            new_y = self._y + (target_y - self._y) * alpha
            if math.hypot(new_x - self._x, new_y - self._y) >= self.dead_zone_px:
                self._x, self._y = new_x, new_y
        return int(round(self._x)), int(round(self._y))

    def reset(self) -> None:
        self._x = self._y = None


class PinchStateMachine:
    """Pinch = click; pinch held and moved = drag. Release decides."""

    def __init__(self, *, drag_hold_seconds: float = 0.25, drag_move_px: float = 12.0) -> None:
        self.drag_hold_seconds = drag_hold_seconds
        self.drag_move_px = drag_move_px
        self.state = "idle"  # idle | pinched | dragging
        self._since = 0.0
        self._start: tuple[int, int] = (0, 0)

    def update(
        self, pinching: bool, pos: tuple[int, int], timestamp: float | None = None
    ) -> str | None:
        """Returns 'click' | 'drag_start' | 'drag_end' | None."""
        now = time.monotonic() if timestamp is None else timestamp
        if pinching and self.state == "idle":
            self.state, self._since, self._start = "pinched", now, pos
            return None
        if pinching and self.state == "pinched":
            moved = math.hypot(pos[0] - self._start[0], pos[1] - self._start[1])
            if now - self._since >= self.drag_hold_seconds and moved >= self.drag_move_px:
                self.state = "dragging"
                return "drag_start"
            return None
        if not pinching and self.state == "pinched":
            self.state = "idle"
            return "click"
        if not pinching and self.state == "dragging":
            self.state = "idle"
            return "drag_end"
        return None

    def force_release(self) -> bool:
        """Emergency release; True if a drag was active."""
        was_dragging = self.state == "dragging"
        self.state = "idle"
        return was_dragging


class MouseController:
    def __init__(self, backend: MouseBackend | None = None, mapper: CursorMapper | None = None):
        self.backend = backend or PyAutoGuiBackend()
        self.mapper = mapper or CursorMapper()
        self.pinch = PinchStateMachine()
        self._dragging = False

    def move(self, nx: float, ny: float) -> tuple[int, int]:
        pos = self.mapper.map(nx, ny)
        self.backend.move_to(*pos)
        return pos

    def click(self, button: str = "left") -> None:
        self.backend.click(button)

    def right_click(self) -> None:
        self.backend.click("right")

    def pinch_update(self, pinching: bool, pos: tuple[int, int], timestamp=None) -> str | None:
        event = self.pinch.update(pinching, pos, timestamp)
        if event == "click":
            self.backend.click("left")
        elif event == "drag_start":
            self.backend.mouse_down("left")
            self._dragging = True
        elif event == "drag_end":
            self.backend.mouse_up("left")
            self._dragging = False
        return event

    def release_drag(self) -> None:
        if self._dragging or self.pinch.force_release():
            self.backend.mouse_up("left")
        self._dragging = False
