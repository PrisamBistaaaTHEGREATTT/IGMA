import unittest

from igma.core.gesture_classifier import Gesture
from igma.core.gesture_context import ContextEngine
from igma.core.gesture_dispatcher import GestureDispatcher


class TestDispatcher(unittest.TestCase):
    def setUp(self):
        self.executed = []
        self.dispatcher = GestureDispatcher(
            ContextEngine(),
            lambda action, gesture, conf: self.executed.append(action) or True,
        )

    def test_continuous_fires_every_frame(self):
        for t in (0.0, 0.03, 0.06):
            self.assertEqual(
                self.dispatcher.process(Gesture.INDEX_POINT, 0.9, t), "mouse:move")
        self.assertEqual(len(self.executed), 3)

    def test_discrete_fires_once_per_hold(self):
        self.assertEqual(
            self.dispatcher.process(Gesture.SWIPE_RIGHT, 0.9, 0.0), "shortcut:alt+tab")
        self.assertIsNone(self.dispatcher.process(Gesture.SWIPE_RIGHT, 0.9, 0.1))
        self.dispatcher.process(Gesture.NONE, 0.0, 0.2)
        # Cooldown (0.35s) still blocks an instant re-fire.
        self.assertIsNone(self.dispatcher.process(Gesture.SWIPE_RIGHT, 0.9, 0.25))
        self.assertEqual(
            self.dispatcher.process(Gesture.SWIPE_RIGHT, 0.9, 0.5), "shortcut:alt+tab")

    def test_hold_required_action(self):
        # Four-finger show-desktop needs 0.8s hold.
        self.assertIsNone(self.dispatcher.process(Gesture.FOUR_FINGER, 0.95, 0.0))
        self.assertIsNone(self.dispatcher.process(Gesture.FOUR_FINGER, 0.95, 0.5))
        self.assertEqual(
            self.dispatcher.process(Gesture.FOUR_FINGER, 0.95, 0.9), "system:show_desktop")

    def test_low_confidence_rejected(self):
        self.assertIsNone(self.dispatcher.process(Gesture.INDEX_POINT, 0.3, 0.0))
        self.assertEqual(self.executed, [])

    def test_unmapped_gesture(self):
        self.assertIsNone(self.dispatcher.process(Gesture.THUMBS_UP, 0.9, 0.0))


if __name__ == "__main__":
    unittest.main()
