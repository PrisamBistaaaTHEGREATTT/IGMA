import json
import tempfile
import unittest
from pathlib import Path

from igma.config.settings_manager import SettingsManager, load_defaults
from igma.studio.calibration import calibrate


class TestConfig(unittest.TestCase):
    def test_defaults_present(self):
        defaults = load_defaults()
        self.assertEqual(defaults["hotkeys"]["emergency_stop"], "f8")
        self.assertEqual(defaults["hotkeys"]["reactivate"], "f9")

    def test_round_trip_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            manager = SettingsManager(path)
            manager.set("cursor.sensitivity", 1.6)
            manager.set("camera_index", 2)
            manager.save()
            reloaded = SettingsManager(path)
            self.assertEqual(reloaded.get("cursor.sensitivity"), 1.6)
            self.assertEqual(reloaded.get("camera_index"), 2)
            # Untouched defaults survive the merge.
            self.assertEqual(reloaded.get("cursor.smoothing"), 0.35)

    def test_values_clamped_and_types_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = SettingsManager(Path(tmp) / "s.json")
            manager.set("min_confidence", 5.0)
            self.assertEqual(manager.get("min_confidence"), 1.0)
            with self.assertRaises(ValueError):
                manager.set("camera_index", -1)

    def test_corrupt_file_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            path.write_text("{not json")
            manager = SettingsManager(path)
            self.assertEqual(manager.get("camera_index"), 0)

    def test_unknown_keys_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            path.write_text(json.dumps({"hacker": True, "camera_index": 1}))
            manager = SettingsManager(path)
            self.assertEqual(manager.get("camera_index"), 1)
            self.assertIsNone(manager.get("hacker"))


class TestCalibration(unittest.TestCase):
    def test_calibrate_from_samples(self):
        samples = [(0.2 + 0.06 * i, 0.25 + 0.05 * i) for i in range(11)]
        result = calibrate(samples, jitter_samples=[(0.5, 0.5), (0.505, 0.5)] * 3)
        self.assertLess(result.active_left, result.active_right)
        self.assertGreaterEqual(result.dead_zone_px, 1.0)
        self.assertTrue(0.6 <= result.sensitivity <= 2.0)

    def test_too_few_samples(self):
        with self.assertRaises(ValueError):
            calibrate([(0.5, 0.5)] * 3)


if __name__ == "__main__":
    unittest.main()
