"""Two-finger scroll: vertical fingertip motion → wheel steps."""

from __future__ import annotations


class ScrollController:
    def __init__(self, backend, *, gain: float = 40.0, invert: bool = False) -> None:
        self.backend = backend
        self.gain = gain
        self.invert = invert
        self._last_y: float | None = None
        self._accumulator = 0.0

    def reset(self) -> None:
        self._last_y = None
        self._accumulator = 0.0

    def update(self, ny: float) -> int:
        """Feed normalised fingertip y; returns wheel steps emitted."""
        if self._last_y is None:
            self._last_y = ny
            return 0
        delta = (self._last_y - ny) * self.gain  # hand up = scroll up
        self._last_y = ny
        if self.invert:
            delta = -delta
        self._accumulator += delta
        steps = int(self._accumulator)
        if steps:
            self._accumulator -= steps
            self.backend.scroll(steps)
        return steps
