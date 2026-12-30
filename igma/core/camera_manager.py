"""Camera access via OpenCV (lazy import; module imports without cv2)."""

from __future__ import annotations

import logging
from typing import Iterator

logger = logging.getLogger(__name__)


class CameraError(RuntimeError):
    pass


def _cv2():
    try:
        import cv2  # type: ignore
    except ImportError as exc:
        raise CameraError(
            "OpenCV is not installed. Install dependencies: pip install -r requirements.txt"
        ) from exc
    return cv2


def list_cameras(max_index: int = 5) -> list[int]:
    """Return indices of cameras that open successfully (empty without cv2)."""
    try:
        cv2 = _cv2()
    except CameraError:
        return []
    found: list[int] = []
    for index in range(max_index):
        cap = cv2.VideoCapture(index)
        try:
            if cap.isOpened():
                found.append(index)
        finally:
            cap.release()
    return found


class CameraManager:
    def __init__(self, index: int = 0, width: int = 1280, height: int = 720) -> None:
        self.index, self.width, self.height = index, width, height
        self._cap = None

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def open(self) -> None:
        cv2 = _cv2()
        cap = cv2.VideoCapture(self.index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if not cap.isOpened():
            cap.release()
            raise CameraError(
                f"Could not open camera {self.index}. Check the camera is connected, "
                "not in use by another app, and that camera permission is granted."
            )
        self._cap = cap
        logger.info("Camera %d opened", self.index)

    def frames(self) -> Iterator:
        """Yield BGR frames until the camera fails or close() is called."""
        if not self.is_open:
            self.open()
        failures = 0
        while self.is_open:
            ok, frame = self._cap.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 30:
                    raise CameraError("Camera stopped delivering frames (disconnected?)")
                continue
            failures = 0
            yield frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            logger.info("Camera closed")

    def __enter__(self) -> "CameraManager":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
