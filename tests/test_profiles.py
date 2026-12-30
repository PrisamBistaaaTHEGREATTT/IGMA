import json
import tempfile
import unittest
from pathlib import Path

from igma.studio.gesture_profiles import ProfileStore
from igma.studio.gesture_validator import (
    ValidationError,
    find_conflicts,
    validate_profile,
)


class TestProfiles(unittest.TestCase):
    def test_create_and_map(self):
        store = ProfileStore()
        store.create("gaming", {"fist": "shortcut:space"})
        self.assertIn("gaming", store.list_profiles())
        store.set_mapping("gaming", "open_palm", "media:play_pause")
        self.assertEqual(store.get("gaming").mappings["open_palm"], "media:play_pause")
        store.set_mapping("gaming", "open_palm", None)
        self.assertNotIn("open_palm", store.get("gaming").mappings)

    def test_invalid_mapping_rejected(self):
        store = ProfileStore()
        with self.assertRaises(ValidationError):
            store.create("bad", {"fist": "shell:rm -rf /"})
        with self.assertRaises(ValidationError):
            store.create("bad2", {"not_a_gesture": "mouse:click"})
        with self.assertRaises(ValidationError):
            store.set_mapping("desktop", "fist", "shortcut:alt+banana")

    def test_export_import_round_trip(self):
        store = ProfileStore()
        store.create("custom", {"thumbs_up": "shortcut:enter"})
        with tempfile.TemporaryDirectory() as tmp:
            path = store.export_json(Path(tmp) / "profiles.json", ["custom"])
            other = ProfileStore()
            imported = other.import_json(path)
            self.assertEqual(imported, ["custom"])
            self.assertEqual(other.get("custom").mappings["thumbs_up"], "shortcut:enter")

    def test_import_rejects_bad_bundle_atomically(self):
        store = ProfileStore()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps({
                "igma_profile_bundle": 1,
                "profiles": [
                    {"name": "good", "mappings": {"fist": "mouse:click"}},
                    {"name": "evil", "mappings": {"fist": "exec:whatever"}},
                ],
            }))
            with self.assertRaises(ValidationError):
                store.import_json(path)
            self.assertNotIn("good", store.list_profiles())  # nothing half-imported

    def test_validator_ranges_and_conflicts(self):
        with self.assertRaises(ValidationError):
            validate_profile({"name": "x", "cooldown_seconds": 99})
        conflicts = find_conflicts({"index_point": "mouse:move", "pinch": "mouse:move"})
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(find_conflicts({"index_point": "mouse:move"}), [])

    def test_restore_defaults(self):
        store = ProfileStore()
        store.set_mapping("desktop", "fist", "shortcut:space")
        store.restore_defaults()
        self.assertEqual(store.get("desktop").mappings["fist"], "mouse:right_click")


if __name__ == "__main__":
    unittest.main()
