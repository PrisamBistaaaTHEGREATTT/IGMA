"""Synthetic 21-landmark hand fixtures (no camera/MediaPipe needed)."""

from __future__ import annotations

# MCP x positions for index/middle/ring/pinky
_MCP_X = {"index": 0.42, "middle": 0.50, "ring": 0.58, "pinky": 0.65}
_ORDER = ["index", "middle", "ring", "pinky"]


def make_hand(
    *,
    index: bool = False,
    middle: bool = False,
    ring: bool = False,
    pinky: bool = False,
    thumb: bool = False,
    pinch: bool = False,
    thumbs_up: bool = False,
    offset: tuple[float, float] = (0.0, 0.0),
) -> list[tuple[float, float, float]]:
    """Build landmarks; extended fingers point up, folded curl toward wrist."""
    extended = {"index": index, "middle": middle, "ring": ring, "pinky": pinky}
    if pinch:
        extended["index"] = True
        extended["middle"] = False
    landmarks: list[tuple[float, float, float]] = [(0.5, 0.8, 0.0)]  # wrist
    # Thumb chain (1..4)
    if pinch:
        landmarks += [(0.40, 0.65, 0), (0.40, 0.55, 0), (0.42, 0.40, 0), (0.44, 0.27, 0)]
    elif thumbs_up:
        landmarks += [(0.40, 0.68, 0), (0.37, 0.62, 0), (0.34, 0.55, 0), (0.30, 0.40, 0)]
    elif thumb:
        landmarks += [(0.40, 0.68, 0), (0.36, 0.62, 0), (0.32, 0.55, 0), (0.26, 0.45, 0)]
    else:
        landmarks += [(0.42, 0.68, 0), (0.41, 0.64, 0), (0.40, 0.62, 0), (0.40, 0.60, 0)]
    for name in _ORDER:
        x = _MCP_X[name]
        if extended[name]:
            landmarks += [(x, 0.55, 0), (x, 0.42, 0), (x, 0.33, 0), (x, 0.25, 0)]
        else:
            landmarks += [(x, 0.55, 0), (x, 0.45, 0), (x, 0.50, 0), (x, 0.54, 0)]
    ox, oy = offset
    return [(x + ox, y + oy, z) for x, y, z in landmarks]


class FakeMouseBackend:
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def move_to(self, x, y):
        self.events.append(("move", x, y))

    def click(self, button="left"):
        self.events.append(("click", button))

    def mouse_down(self, button="left"):
        self.events.append(("down", button))

    def mouse_up(self, button="left"):
        self.events.append(("up", button))

    def scroll(self, amount):
        self.events.append(("scroll", amount))

    def screen_size(self):
        return (1920, 1080)
