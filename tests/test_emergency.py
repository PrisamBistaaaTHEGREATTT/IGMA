import tempfile
import unittest
from pathlib import Path

from igma.app import IgmaApp
from igma.config.settings_manager import SettingsManager
from igma.core.gesture_classifier import Gesture
from igma.core.gesture_context import ContextEngine
from igma.core.gesture_dispatcher import GestureDispatcher
from igma.interactions.mouse_controller import MouseController
from tests.fixtures import FakeMouseBackend, make_hand


class TestEmergencyStop(unittest.TestCase):
    def test_dispatcher_gate_and_release(self):
        released = []
        dispatcher = GestureDispatcher(
            ContextEngine(), lambda *a: True,
            on_emergency_release=lambda: released.append(True))
        dispatcher.emergency_stop()
        self.assertEqual(released, [True])
        self.assertIsNone(dispatcher.process(Gesture.INDEX_POINT, 0.95, 0.0))
        dispatcher.reactivate()
        self.assertEqual(dispatcher.process(Gesture.INDEX_POINT, 0.95, 1.0), "mouse:move")

    def test_app_pipeline_and_estop_releases_drag(self):
        backend = FakeMouseBackend()
        with tempfile.TemporaryDirectory() as tmp:
            app = IgmaApp(
                SettingsManager(Path(tmp) / "s.json"),
                mouse=MouseController(backend=backend),
            )
            self.assertEqual(
                app.process_landmarks(make_hand(index=True), timestamp=0.0), "mouse:move")
            # Pinch, move far, hold -> drag starts (mouse down).
            app.process_landmarks(make_hand(pinch=True), timestamp=0.1)
            app.process_landmarks(
                make_hand(pinch=True, offset=(0.25, 0.0)), timestamp=0.5)
            self.assertIn(("down", "left"), backend.events)
            app.emergency_stop()
            self.assertIn(("up", "left"), backend.events)
            self.assertIsNone(
                app.process_landmarks(make_hand(index=True), timestamp=1.0))
            app.reactivate()
            self.assertEqual(
                app.process_landmarks(make_hand(index=True), timestamp=2.0), "mouse:move")


if __name__ == "__main__":
    unittest.main()
