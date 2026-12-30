"""Air drawing: stroke model, tools, undo/redo, PNG/PPM export.

Pure Python. PNG export uses Pillow when installed; otherwise a pure-Python
PPM writer guarantees export always works.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

PALETTE: list[tuple[str, tuple[int, int, int]]] = [
    ("electric blue", (80, 160, 255)),
    ("violet", (160, 110, 255)),
    ("mint", (110, 240, 190)),
    ("amber", (255, 200, 90)),
    ("rose", (255, 120, 150)),
    ("white", (245, 245, 250)),
]
TOOLS = ("pen", "eraser")


@dataclass
class Stroke:
    points: list[tuple[float, float]] = field(default_factory=list)
    color: tuple[int, int, int] = PALETTE[0][1]
    width: int = 4
    tool: str = "pen"

    def add_point(self, x: float, y: float, *, min_distance: float = 0.002) -> bool:
        if self.points:
            px, py = self.points[-1]
            if math.hypot(x - px, y - py) < min_distance:
                return False
        self.points.append((x, y))
        return True


class DrawingController:
    """Canvas state for air drawing. Coordinates are normalised 0..1."""

    def __init__(self, width: int = 1280, height: int = 720) -> None:
        self.width, self.height = width, height
        self.strokes: list[Stroke] = []
        self._redo: list[Stroke] = []
        self._current: Stroke | None = None
        self.pen_down = True
        self.tool = "pen"
        self.color_index = 0
        self.brush_width = 4
        self._smooth: tuple[float, float] | None = None

    @property
    def color(self) -> tuple[int, int, int]:
        return PALETTE[self.color_index][1]

    @property
    def color_name(self) -> str:
        return PALETTE[self.color_index][0]

    def cycle_tool(self) -> str:
        """Two-finger gesture: pen → next colour → … → eraser → pen."""
        if self.tool == "eraser":
            self.tool, self.color_index = "pen", 0
        elif self.color_index < len(PALETTE) - 1:
            self.color_index += 1
        else:
            self.tool = "eraser"
        return f"{self.tool}:{self.color_name}" if self.tool == "pen" else "eraser"

    def set_brush_width(self, width: int) -> int:
        self.brush_width = min(max(int(width), 1), 40)
        return self.brush_width

    def toggle_pen(self) -> bool:
        self.pen_down = not self.pen_down
        if not self.pen_down:
            self.end_stroke()
        return self.pen_down

    def draw_point(self, x: float, y: float, *, smoothing: float = 0.5) -> bool:
        if not self.pen_down:
            return False
        x, y = min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)
        if self._smooth is None:
            self._smooth = (x, y)
        else:
            sx, sy = self._smooth
            self._smooth = (sx + (x - sx) * smoothing, sy + (y - sy) * smoothing)
        if self._current is None:
            self._current = Stroke(
                color=self.color,
                width=self.brush_width * (3 if self.tool == "eraser" else 1),
                tool=self.tool,
            )
            self.strokes.append(self._current)
            self._redo.clear()
        return self._current.add_point(*self._smooth)

    def end_stroke(self) -> None:
        if self._current is not None and len(self._current.points) < 2:
            self.strokes.remove(self._current)
        self._current = None
        self._smooth = None

    def undo(self) -> bool:
        self.end_stroke()
        if not self.strokes:
            return False
        self._redo.append(self.strokes.pop())
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self.strokes.append(self._redo.pop())
        return True

    def clear(self) -> int:
        count = len(self.strokes)
        self.strokes.clear()
        self._redo.clear()
        self._current = None
        self._smooth = None
        return count

    # -- export ---------------------------------------------------------
    def _rasterise(self) -> list[list[tuple[int, int, int]]]:
        bg = (10, 12, 20)
        pixels = [[bg] * self.width for _ in range(self.height)]
        for stroke in self.strokes:
            colour = bg if stroke.tool == "eraser" else stroke.color
            radius = max(stroke.width // 2, 1)
            pts = [(int(x * (self.width - 1)), int(y * (self.height - 1))) for x, y in stroke.points]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                steps = max(abs(x1 - x0), abs(y1 - y0), 1)
                for i in range(steps + 1):
                    cx, cy = x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps
                    for dy in range(-radius, radius + 1):
                        for dx in range(-radius, radius + 1):
                            if dx * dx + dy * dy <= radius * radius:
                                px, py = cx + dx, cy + dy
                                if 0 <= px < self.width and 0 <= py < self.height:
                                    pixels[py][px] = colour
        return pixels

    def export(self, path: str | Path) -> Path:
        """Export PNG via Pillow if available; else PPM (same stem)."""
        path = Path(path)
        pixels = self._rasterise()
        try:
            from PIL import Image  # type: ignore

            flat = [px for row in pixels for px in row]
            image = Image.new("RGB", (self.width, self.height))
            image.putdata(flat)
            out = path.with_suffix(".png")
            image.save(out)
            return out
        except ImportError:
            out = path.with_suffix(".ppm")
            with out.open("wb") as fh:
                fh.write(f"P6\n{self.width} {self.height}\n255\n".encode())
                for row in pixels:
                    for r, g, b in row:
                        fh.write(bytes((r, g, b)))
            logger.info("Pillow not installed; exported PPM instead of PNG")
            return out
