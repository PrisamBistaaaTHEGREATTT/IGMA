"""Pure gesture classification from 21 MediaPipe hand landmarks.

No third-party imports: landmarks are ``(x, y, z)`` tuples in normalised
image coordinates (x right, y down). Finger extension compares fingertip and
PIP-joint distances to the wrist, which is robust to hand rotation.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum

Landmark = tuple[float, float, float]

# MediaPipe landmark indices
WRIST = 0
THUMB_TIP, THUMB_IP, THUMB_MCP = 4, 3, 2
INDEX_TIP, INDEX_PIP, INDEX_MCP = 8, 6, 5
MIDDLE_TIP, MIDDLE_PIP, MIDDLE_MCP = 12, 10, 9
RING_TIP, RING_PIP = 16, 14
PINKY_TIP, PINKY_PIP = 20, 18

_FINGERS = {
    "index": (INDEX_TIP, INDEX_PIP),
    "middle": (MIDDLE_TIP, MIDDLE_PIP),
    "ring": (RING_TIP, RING_PIP),
    "pinky": (PINKY_TIP, PINKY_PIP),
}


class Gesture(str, Enum):
    NONE = "none"
    OPEN_PALM = "open_palm"
    FIST = "fist"
    INDEX_POINT = "index_point"
    PINCH = "pinch"
    TWO_FINGER = "two_finger"
    THREE_FINGER = "three_finger"
    FOUR_FINGER = "four_finger"
    THUMBS_UP = "thumbs_up"
    SWIPE_LEFT = "swipe_left"
    SWIPE_RIGHT = "swipe_right"
    SWIPE_UP = "swipe_up"
    SWIPE_DOWN = "swipe_down"


@dataclass(frozen=True)
class GestureResult:
    gesture: Gesture
    confidence: float  # 0..1
    fingers: dict[str, bool] = field(default_factory=dict)
    pinch_ratio: float = 1.0


def _dist(a: Landmark, b: Landmark) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def hand_scale(landmarks: list[Landmark]) -> float:
    """Wrist→middle-MCP distance; a stable size reference for thresholds."""
    return max(_dist(landmarks[WRIST], landmarks[MIDDLE_MCP]), 1e-6)


def finger_states(landmarks: list[Landmark]) -> dict[str, bool]:
    """Which fingers are extended (thumb included)."""
    wrist = landmarks[WRIST]
    states: dict[str, bool] = {}
    for name, (tip, pip) in _FINGERS.items():
        states[name] = _dist(landmarks[tip], wrist) > _dist(landmarks[pip], wrist) * 1.08
    # Thumb: extended when its tip is far from the index MCP relative to scale.
    states["thumb"] = (
        _dist(landmarks[THUMB_TIP], landmarks[INDEX_MCP]) > hand_scale(landmarks) * 0.55
    )
    return states


def pinch_ratio(landmarks: list[Landmark]) -> float:
    """Thumb-tip↔index-tip distance relative to hand size (small = pinching)."""
    return _dist(landmarks[THUMB_TIP], landmarks[INDEX_TIP]) / hand_scale(landmarks)


def classify(
    landmarks: list[Landmark] | None, *, pinch_threshold: float = 0.35
) -> GestureResult:
    """Classify a static pose. Returns Gesture.NONE for missing/short input."""
    if not landmarks or len(landmarks) < 21:
        return GestureResult(Gesture.NONE, 0.0)
    fingers = finger_states(landmarks)
    ratio = pinch_ratio(landmarks)
    extended = [name for name in ("index", "middle", "ring", "pinky") if fingers[name]]
    count = len(extended)

    if ratio < pinch_threshold and fingers["index"] and not fingers["middle"]:
        confidence = max(0.5, min(1.0, 1.0 - ratio / pinch_threshold * 0.5))
        return GestureResult(Gesture.PINCH, confidence, fingers, ratio)

    if count == 4:
        gesture = Gesture.OPEN_PALM if fingers["thumb"] else Gesture.FOUR_FINGER
        return GestureResult(gesture, 0.95, fingers, ratio)
    if count == 3:
        return GestureResult(Gesture.THREE_FINGER, 0.9, fingers, ratio)
    if count == 2 and fingers["index"] and fingers["middle"]:
        return GestureResult(Gesture.TWO_FINGER, 0.9, fingers, ratio)
    if count == 1 and fingers["index"]:
        return GestureResult(Gesture.INDEX_POINT, 0.92, fingers, ratio)
    if count == 0:
        thumb_up = fingers["thumb"] and landmarks[THUMB_TIP][1] < landmarks[THUMB_IP][1]
        if thumb_up:
            return GestureResult(Gesture.THUMBS_UP, 0.88, fingers, ratio)
        return GestureResult(Gesture.FIST, 0.9, fingers, ratio)
    return GestureResult(Gesture.NONE, 0.3, fingers, ratio)


class SwipeDetector:
    """Stateful swipe detection from index-fingertip velocity.

    Feed fingertip positions each frame; a swipe fires once when displacement
    inside the time window exceeds the threshold with a dominant axis, then a
    cooldown suppresses repeats.
    """

    def __init__(
        self,
        *,
        window_seconds: float = 0.35,
        min_displacement: float = 0.16,
        axis_ratio: float = 1.6,
        cooldown_seconds: float = 0.6,
    ) -> None:
        self.window = window_seconds
        self.min_displacement = min_displacement
        self.axis_ratio = axis_ratio
        self.cooldown = cooldown_seconds
        self._history: list[tuple[float, float, float]] = []
        self._last_fired = -1e9

    def reset(self) -> None:
        self._history.clear()

    def update(
        self, x: float, y: float, timestamp: float | None = None
    ) -> Gesture | None:
        now = time.monotonic() if timestamp is None else timestamp
        self._history.append((now, x, y))
        self._history = [h for h in self._history if now - h[0] <= self.window]
        if len(self._history) < 3 or now - self._last_fired < self.cooldown:
            return None
        t0, x0, y0 = self._history[0]
        dx, dy = x - x0, y - y0
        adx, ady = abs(dx), abs(dy)
        gesture: Gesture | None = None
        if adx >= self.min_displacement and adx >= ady * self.axis_ratio:
            gesture = Gesture.SWIPE_RIGHT if dx > 0 else Gesture.SWIPE_LEFT
        elif ady >= self.min_displacement and ady >= adx * self.axis_ratio:
            gesture = Gesture.SWIPE_DOWN if dy > 0 else Gesture.SWIPE_UP
        if gesture is not None:
            self._last_fired = now
            self._history.clear()
        return gesture
