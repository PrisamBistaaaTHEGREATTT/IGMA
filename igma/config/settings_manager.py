"""Settings persistence: defaults merge, validation, atomic JSON saves."""

from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
_DEFAULTS_PATH = Path(__file__).with_name("defaults.json")

_RANGES: dict[str, tuple[float, float]] = {
    "min_confidence": (0.0, 1.0),
    "pinch_threshold": (0.05, 0.9),
    "scroll_gain": (1.0, 500.0),
}
_CURSOR_RANGES: dict[str, tuple[float, float]] = {
    "sensitivity": (0.2, 3.0),
    "smoothing": (0.01, 1.0),
    "dead_zone_px": (0.0, 30.0),
    "active_left": (0.0, 0.49),
    "active_top": (0.0, 0.49),
    "active_right": (0.51, 1.0),
    "active_bottom": (0.51, 1.0),
}


def load_defaults() -> dict:
    return json.loads(_DEFAULTS_PATH.read_text(encoding="utf-8"))


def _deep_merge(base: dict, override: dict) -> dict:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        elif key in merged:
            merged[key] = value
        else:
            logger.warning("Ignoring unknown setting %r", key)
    return merged


def validate_settings(settings: dict) -> dict:
    """Clamp/validate known settings; raises ValueError on wrong types."""
    for key, (low, high) in _RANGES.items():
        value = settings.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f"Setting {key} must be a number")
        settings[key] = min(max(float(value), low), high)
    cursor = settings.get("cursor", {})
    for key, (low, high) in _CURSOR_RANGES.items():
        value = cursor.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f"Setting cursor.{key} must be a number")
        cursor[key] = min(max(float(value), low), high)
    if not isinstance(settings.get("camera_index"), int) or settings["camera_index"] < 0:
        raise ValueError("camera_index must be a non-negative integer")
    opacity = settings.get("overlay", {}).get("opacity", 0.92)
    if not isinstance(opacity, (int, float)) or not 0.1 <= float(opacity) <= 1.0:
        raise ValueError("overlay.opacity must be 0.1..1.0")
    return settings


class SettingsManager:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else Path.home() / ".igma" / "settings.json"
        self.settings: dict[str, Any] = load_defaults()
        self.load()

    def load(self) -> dict:
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(stored, dict):
                    self.settings = validate_settings(_deep_merge(load_defaults(), stored))
            except (ValueError, json.JSONDecodeError):
                logger.exception("Corrupt settings at %s; using defaults", self.path)
                self.settings = load_defaults()
        return self.settings

    def get(self, key: str, default: Any = None) -> Any:
        node: Any = self.settings
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key: str, value: Any) -> None:
        parts = key.split(".")
        node = self.settings
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
        validate_settings(self.settings)

    def save(self) -> Path:
        validate_settings(self.settings)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, indent=2)
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        return self.path
