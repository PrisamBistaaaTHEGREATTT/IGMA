"""Camera access via OpenCV (lazy import; module imports without cv2).

Startup is staged and logged: backend selection -> VideoCapture ->
isOpened check -> first-frame validation. ``open()`` only succeeds after a
real frame has been read, so callers never report RUNNING for a camera that
opened but delivers nothing (occupied device, permission denial, dead driver).
"""

from __future__ import annotations

import logging
import platform
import threading
import time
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


def _backends(cv2) -> list[tuple[str, int]]:
    """Capture backends to try, best first for this platform."""
    if platform.system() == "Windows":
        # DirectShow is far more reliable than the default MSMF backend for
        # plain webcams and fails fast when the device is occupied.
        return [("CAP_DSHOW", cv2.CAP_DSHOW), ("default", cv2.CAP_ANY)]
    return [("default", cv2.CAP_ANY)]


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
    def __init__(self, index: int = 0, width: int = 1280, height: int = 720,
                 first_frame_timeout: float = 5.0) -> None:
        self.index, self.width, self.height = index, width, height
        self.first_frame_timeout = first_frame_timeout
        self.backend_name: str | None = None
        self._cap = None
        self._first_frame = None

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def open(self) -> None:
        """Open the camera and validate it delivers a frame. Raises CameraError."""
        cv2 = _cv2()
        thread = threading.current_thread().name
        errors: list[str] = []
        for backend_name, backend in _backends(cv2):
            logger.info("[camera] stage=open index=%d backend=%s thread=%s",
                        self.index, backend_name, thread)
            cap = cv2.VideoCapture(self.index, backend)
            try:
                if not cap.isOpened():
                    errors.append(f"{backend_name}: VideoCapture did not open")
                    logger.warning("[camera] stage=open FAILED index=%d backend=%s "
                                   "reason=not-opened", self.index, backend_name)
                    cap.release()
                    continue
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                frame = self._read_first_frame(cap)
                if frame is None:
                    errors.append(
                        f"{backend_name}: opened but no frame within "
                        f"{self.first_frame_timeout:.0f}s (camera occupied by "
                        "another app, permission denied, or driver error)")
                    logger.warning("[camera] stage=first-frame FAILED index=%d "
                                   "backend=%s reason=no-frame",
                                   self.index, backend_name)
                    cap.release()
                    continue
            except Exception as exc:  # cv2.error and friends
                errors.append(f"{backend_name}: {type(exc).__name__}: {exc}")
                logger.warning("[camera] stage=open FAILED index=%d backend=%s "
                               "error=%s: %s", self.index, backend_name,
                               type(exc).__name__, exc)
                cap.release()
                continue
            self._cap = cap
            self.backend_name = backend_name
            self._first_frame = frame
            shape = getattr(frame, "shape", (None, None))
            logger.info("[camera] stage=ready index=%d backend=%s thread=%s "
                        "frame=%sx%s", self.index, backend_name, thread,
                        shape[1] if len(shape) > 1 else None, shape[0])
            return
        raise CameraError(
            f"Could not start camera {self.index} ({'; '.join(errors)}). "
            "Check the camera is connected, not in use by another app "
            "(Zoom/Teams/browser), and that Windows camera permission is "
            "granted for desktop apps (Settings > Privacy > Camera).")

    def _read_first_frame(self, cap):
        deadline = time.monotonic() + self.first_frame_timeout
        while time.monotonic() < deadline:
            ok, frame = cap.read()
            if ok and frame is not None:
                return frame
            time.sleep(0.05)
        return None

    def frames(self) -> Iterator:
        """Yield BGR frames until the camera fails or close() is called."""
        if not self.is_open:
            self.open()
        if self._first_frame is not None:
            frame, self._first_frame = self._first_frame, None
            yield frame
        failures = 0
        while self.is_open:
            ok, frame = self._cap.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 30:
                    raise CameraError("Camera stopped delivering frames (disconnected?)")
                time.sleep(0.01)
                continue
            failures = 0
            yield frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            self._first_frame = None
            logger.info("[camera] stage=closed index=%d backend=%s",
                        self.index, self.backend_name)

    def __enter__(self) -> "CameraManager":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
