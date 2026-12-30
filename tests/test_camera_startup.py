"""Camera startup pipeline: state machine, failures, stop/retry.

Regression tests for: Start button changed UI state but camera never
activated. Root causes covered here:
- MediaPipe 1.x removed mp.solutions -> AttributeError killed the vision
  thread silently (only CameraError/TrackerError were caught).
- camera_connected was set before any frame arrived; the dashboard set
  "Stop camera" optimistically and never reset it on failure.
"""

from __future__ import annotations

import sys
import types
import unittest
from unittest import mock

import numpy as np

from igma.app import CameraState, IgmaApp
from igma.core.camera_manager import CameraError, CameraManager
from igma.core.hand_tracker import HandTracker, TrackerError


def fake_frame():
    return np.zeros((4, 6, 3), dtype=np.uint8)


class FakeCapture:
    def __init__(self, opened=True, frames=None):
        self._opened = opened
        self._frames = list(frames or [])
        self.released = False

    def isOpened(self):  # noqa: N802 - cv2 naming
        return self._opened

    def set(self, *_args):
        return True

    def read(self):
        if self._frames:
            return True, self._frames.pop(0)
        return False, None

    def release(self):
        self.released = True
        self._opened = False


def fake_cv2(capture):
    module = types.ModuleType("cv2")
    module.CAP_DSHOW = 700
    module.CAP_ANY = 0
    module.CAP_PROP_FRAME_WIDTH = 3
    module.CAP_PROP_FRAME_HEIGHT = 4
    module.VideoCapture = lambda *_a, **_k: capture
    return module


class CameraManagerStartupTest(unittest.TestCase):
    def test_open_succeeds_only_after_first_frame(self):
        capture = FakeCapture(opened=True, frames=[fake_frame(), fake_frame()])
        with mock.patch.dict(sys.modules, {"cv2": fake_cv2(capture)}):
            camera = CameraManager(index=0, first_frame_timeout=0.5)
            camera.open()
            self.assertTrue(camera.is_open)
            self.assertEqual(camera.backend_name, "default")
            frames = camera.frames()
            self.assertIsNotNone(next(frames))  # buffered first frame
            camera.close()
            self.assertTrue(capture.released)

    def test_occupied_camera_opened_but_no_frames_fails(self):
        capture = FakeCapture(opened=True, frames=[])  # occupied/permission
        with mock.patch.dict(sys.modules, {"cv2": fake_cv2(capture)}):
            camera = CameraManager(index=0, first_frame_timeout=0.2)
            with self.assertRaises(CameraError) as ctx:
                camera.open()
            self.assertIn("occupied", str(ctx.exception))
            self.assertTrue(capture.released)

    def test_camera_not_opened_fails_with_diagnostic(self):
        capture = FakeCapture(opened=False)
        with mock.patch.dict(sys.modules, {"cv2": fake_cv2(capture)}):
            camera = CameraManager(index=2, first_frame_timeout=0.2)
            with self.assertRaises(CameraError) as ctx:
                camera.open()
            self.assertIn("camera 2", str(ctx.exception))


class TrackerStartupTest(unittest.TestCase):
    def test_mediapipe_without_solutions_raises_tracker_error(self):
        fake_mp = types.ModuleType("mediapipe")  # 1.x: no .solutions
        with mock.patch.dict(sys.modules,
                             {"mediapipe": fake_mp, "cv2": fake_cv2(FakeCapture())}):
            with self.assertRaises(TrackerError) as ctx:
                HandTracker()._ensure()
            self.assertIn("mediapipe==0.10.21", str(ctx.exception))


class FakeCamera:
    index = 0

    def __init__(self, fail=None, frame_count=3):
        self.fail = fail
        self.frame_count = frame_count
        self.closed = False

    def open(self):
        if self.fail:
            raise self.fail

    def frames(self):
        for _ in range(self.frame_count):
            yield fake_frame()

    def close(self):
        self.closed = True


class FakeTracker:
    def _ensure(self):
        return None

    def process(self, _frame):
        return None

    def close(self):
        return None


class AppCameraStateTest(unittest.TestCase):
    def make_app(self):
        return IgmaApp()

    def test_success_reaches_running_then_stopped(self):
        app = self.make_app()
        states = []
        app.events.subscribe("camera_state", lambda _e, s: states.append(s))
        app._set_camera_state(CameraState.STARTING)
        app.run_camera(camera_factory=lambda: FakeCamera(),
                       tracker_factory=FakeTracker)
        self.assertEqual(app.camera_state, CameraState.STOPPED)
        self.assertIn("running", states)

    def test_camera_failure_lands_in_error_and_reports(self):
        app = self.make_app()
        errors = []
        app.run_camera(on_error=errors.append,
                       camera_factory=lambda: FakeCamera(
                           fail=CameraError("Could not start camera 0")),
                       tracker_factory=FakeTracker)
        self.assertEqual(app.camera_state, CameraState.ERROR)
        self.assertFalse(app.camera_connected)
        self.assertEqual(errors, ["Could not start camera 0"])

    def test_unexpected_exception_is_not_swallowed(self):
        app = self.make_app()
        errors = []
        app.run_camera(on_error=errors.append,
                       camera_factory=lambda: FakeCamera(
                           fail=AttributeError("module 'mediapipe' has no "
                                               "attribute 'solutions'")),
                       tracker_factory=FakeTracker)
        self.assertEqual(app.camera_state, CameraState.ERROR)
        self.assertIn("solutions", errors[0])

    def test_retry_after_error_and_stop_releases(self):
        app = self.make_app()
        app.run_camera(camera_factory=lambda: FakeCamera(
                           fail=CameraError("occupied")),
                       tracker_factory=FakeTracker)
        self.assertEqual(app.camera_state, CameraState.ERROR)
        good = FakeCamera(frame_count=2)
        app.run_camera(camera_factory=lambda: good,
                       tracker_factory=FakeTracker)
        self.assertTrue(good.closed)  # released in finally
        self.assertEqual(app.camera_state, CameraState.STOPPED)


if __name__ == "__main__":
    unittest.main()
