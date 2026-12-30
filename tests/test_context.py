import unittest

from igma.core.gesture_classifier import Gesture
from igma.core.gesture_context import ContextEngine, Profile


class TestContext(unittest.TestCase):
    def test_same_gesture_different_meaning(self):
        engine = ContextEngine()
        self.assertEqual(engine.resolve(Gesture.SWIPE_RIGHT), "shortcut:alt+tab")
        engine.switch("presentation")
        self.assertEqual(engine.resolve(Gesture.SWIPE_RIGHT), "shortcut:pagedown")
        engine.switch("media")
        self.assertEqual(engine.resolve(Gesture.SWIPE_RIGHT), "shortcut:right")
        engine.switch("drawing")
        self.assertEqual(engine.resolve(Gesture.SWIPE_RIGHT), "draw:redo")

    def test_manual_switch_immediate(self):
        engine = ContextEngine()
        self.assertTrue(engine.switch("media", source="manual"))
        self.assertEqual(engine.active_mode, "media")

    def test_gesture_switch_needs_hold(self):
        engine = ContextEngine(switch_hold_seconds=0.8)
        self.assertFalse(engine.switch("media", source="gesture", held_seconds=0.2))
        self.assertEqual(engine.active_mode, "desktop")
        self.assertTrue(engine.switch("media", source="gesture", held_seconds=0.9))

    def test_unknown_mode_rejected(self):
        self.assertFalse(ContextEngine().switch("nope"))

    def test_custom_profile_and_builtin_protection(self):
        engine = ContextEngine()
        engine.add_profile(Profile("gaming", {"fist": "shortcut:space"}))
        self.assertTrue(engine.switch("gaming"))
        self.assertEqual(engine.resolve("fist"), "shortcut:space")
        self.assertTrue(engine.remove_profile("gaming"))
        self.assertEqual(engine.active_mode, "desktop")
        self.assertFalse(engine.remove_profile("desktop"))


if __name__ == "__main__":
    unittest.main()
