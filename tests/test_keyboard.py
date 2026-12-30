import unittest

from igma.interactions.keyboard_controller import (
    KeyboardController,
    ShortcutError,
    is_valid_shortcut,
    parse_shortcut,
)
from igma.interactions.media_controller import MediaController, UnsupportedCapability
from igma.interactions.window_controller import WindowController, snap_rect


class TestShortcuts(unittest.TestCase):
    def test_parse_valid(self):
        self.assertEqual(parse_shortcut("alt+shift+tab"), ("alt", "shift", "tab"))
        self.assertEqual(parse_shortcut("F5"), ("f5",))
        self.assertEqual(parse_shortcut("win+d"), ("win", "d"))

    def test_parse_invalid(self):
        for bad in ("", "alt+", "alt+alt+tab", "hyper+tab", "alt+banana",
                    "rm -rf /", "ctrl+;drop", "a+b"):
            with self.assertRaises(ShortcutError, msg=bad):
                parse_shortcut(bad)
            self.assertFalse(is_valid_shortcut(bad))

    def test_execute_uses_injected_press(self):
        pressed = []
        keyboard = KeyboardController(press_fn=pressed.append)
        self.assertTrue(keyboard.execute("alt+tab"))
        self.assertEqual(pressed, [("alt", "tab")])
        with self.assertRaises(ShortcutError):
            keyboard.execute("alt+evil")


class TestMediaAndWindow(unittest.TestCase):
    def test_media_keys(self):
        pressed = []
        media = MediaController(KeyboardController(press_fn=pressed.append))
        media.volume_up(2)
        media.play_pause()
        media.next_track()
        self.assertEqual(pressed, [("volumeup",), ("volumeup",),
                                   ("playpause",), ("nexttrack",)])

    def test_brightness_range_validated(self):
        media = MediaController(KeyboardController(press_fn=lambda k: None))
        with self.assertRaises(ValueError):
            media.set_brightness(150)

    def test_snap_geometry(self):
        self.assertEqual(snap_rect("left", 1920, 1080).width, 960)
        right = snap_rect("right", 1920, 1080)
        self.assertEqual((right.x, right.width), (960, 960))
        with self.assertRaises(ValueError):
            snap_rect("diagonal", 1920, 1080)

    def test_window_requires_arming(self):
        controller = WindowController()
        with self.assertRaises(Exception):
            controller.maximize_active()


if __name__ == "__main__":
    unittest.main()
