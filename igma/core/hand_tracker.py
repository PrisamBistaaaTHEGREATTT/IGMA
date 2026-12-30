"""MediaPipe hand-tracking wrapper (lazy import)."""

from __future__ import annotations

import logging

from igma.core.gesture_classifier import Landmark

logger = logging.getLogger(__name__)


class TrackerError(RuntimeError):
    pass


class HandTracker:
    """Wraps MediaPipe Hands; returns 21 normalised landmarks or None."""

    def __init__(
        self,
        *,
        max_num_hands: int = 1,
        min_detection_confidence: float = 0.6,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        self.max_num_hands = max_num_hands
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence
        self._hands = None
        self._cv2 = None

    def _ensure(self) -> None:
        if self._hands is not None:
            return
        try:
            import cv2  # type: ignore
            import mediapipe as mp  # type: ignore
        except ImportError as exc:
            raise TrackerError(
                "MediaPipe/OpenCV not installed. Run: pip install -r requirements.txt"
            ) from exc
        if not hasattr(mp, "solutions"):
            # MediaPipe 1.x removed the legacy solutions API this tracker
            # uses. Fail loudly with the fix instead of AttributeError
            # killing the vision thread silently.
            raise TrackerError(
                "Installed MediaPipe has no 'solutions' API (MediaPipe 1.x "
                "removed it). Install the pinned version: "
                'pip install "mediapipe==0.10.21" "numpy<2"'
            )
        self._cv2 = cv2
        self._hands = mp.solutions.hands.Hands(
            static_image_mode=False,
            max_num_hands=self.max_num_hands,
            min_detection_confidence=self.min_detection_confidence,
            min_tracking_confidence=self.min_tracking_confidence,
        )

    def process(self, frame_bgr) -> list[Landmark] | None:
        """Detect the primary hand in a BGR frame (mirrored for natural control)."""
        self._ensure()
        frame = self._cv2.flip(frame_bgr, 1)
        rgb = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        result = self._hands.process(rgb)
        if not result.multi_hand_landmarks:
            return None
        hand = result.multi_hand_landmarks[0]
        return [(lm.x, lm.y, lm.z) for lm in hand.landmark]

    def close(self) -> None:
        if self._hands is not None:
            self._hands.close()
            self._hands = None
