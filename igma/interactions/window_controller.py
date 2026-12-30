"""Spatial window control via pygetwindow (guarded, explicit activation).

Snap geometry is pure and tested; OS calls are isolated and fail clearly
when the platform/library is unavailable. Window actions only run after an
explicit activation (dashboard button or held gesture) — never implicitly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class WindowControlError(RuntimeError):
    pass


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int


def snap_rect(region: str, screen_width: int, screen_height: int) -> Rect:
    """Geometry for snap regions: left/right/top/bottom halves, corners, full."""
    w, h = screen_width, screen_height
    regions = {
        "left": Rect(0, 0, w // 2, h),
        "right": Rect(w // 2, 0, w - w // 2, h),
        "top": Rect(0, 0, w, h // 2),
        "bottom": Rect(0, h // 2, w, h - h // 2),
        "top_left": Rect(0, 0, w // 2, h // 2),
        "top_right": Rect(w // 2, 0, w - w // 2, h // 2),
        "bottom_left": Rect(0, h // 2, w // 2, h - h // 2),
        "bottom_right": Rect(w // 2, h // 2, w - w // 2, h - h // 2),
        "full": Rect(0, 0, w, h),
    }
    if region not in regions:
        raise ValueError(f"Unknown snap region {region!r}; expected one of {sorted(regions)}")
    return regions[region]


class WindowController:
    def __init__(self, *, armed: bool = False) -> None:
        self.armed = armed  # explicit activation gate
        self._gw = None

    def arm(self) -> None:
        self.armed = True

    def disarm(self) -> None:
        self.armed = False

    def _lib(self):
        if self._gw is None:
            try:
                import pygetwindow as gw  # type: ignore
            except ImportError as exc:
                raise WindowControlError(
                    "Window control needs the optional package: pip install pygetwindow "
                    "(Windows). It is unavailable on this platform/session."
                ) from exc
            self._gw = gw
        return self._gw

    def _active(self):
        if not self.armed:
            raise WindowControlError(
                "Window control is not armed. Activate it explicitly first "
                "(dashboard Spatial Window Control section)."
            )
        window = self._lib().getActiveWindow()
        if window is None:
            raise WindowControlError("No active window found")
        return window

    def move_active(self, x: int, y: int) -> bool:
        self._active().moveTo(int(x), int(y))
        return True

    def resize_active(self, width: int, height: int) -> bool:
        if width < 100 or height < 100:
            raise ValueError("Window size must be at least 100x100")
        self._active().resizeTo(int(width), int(height))
        return True

    def maximize_active(self) -> bool:
        self._active().maximize()
        return True

    def restore_active(self) -> bool:
        self._active().restore()
        return True

    def snap_active(self, region: str, screen_width: int, screen_height: int) -> Rect:
        rect = snap_rect(region, screen_width, screen_height)
        window = self._active()
        window.restore()
        window.moveTo(rect.x, rect.y)
        window.resizeTo(rect.width, rect.height)
        return rect
