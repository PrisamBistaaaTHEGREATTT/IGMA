"""Gesture profile storage: CRUD plus validated JSON import/export."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from igma.core.gesture_context import ContextEngine, Profile, default_profiles
from igma.studio.gesture_validator import ValidationError, validate_profile

logger = logging.getLogger(__name__)


class ProfileStore:
    """Owns profiles and keeps the ContextEngine in sync."""

    def __init__(self, context: ContextEngine | None = None) -> None:
        self.context = context or ContextEngine()
        if not self.context.profiles:
            for profile in default_profiles().values():
                self.context.add_profile(profile)

    def list_profiles(self) -> list[str]:
        return sorted(self.context.profiles)

    def get(self, name: str) -> Profile:
        return self.context.profiles[name]

    def create(self, name: str, mappings: dict[str, str] | None = None) -> Profile:
        data = validate_profile({"name": name, "mappings": mappings or {}})
        profile = Profile.from_dict(data)
        self.context.add_profile(profile)
        return profile

    def set_mapping(self, profile_name: str, gesture: str, action: str | None) -> None:
        profile = self.get(profile_name)
        mappings = dict(profile.mappings)
        if action is None:
            mappings.pop(gesture, None)
        else:
            mappings[gesture] = action
        validate_profile({**profile.to_dict(), "mappings": mappings})
        profile.mappings = mappings

    def delete(self, name: str) -> bool:
        return self.context.remove_profile(name)

    def restore_defaults(self) -> None:
        for profile in default_profiles().values():
            self.context.add_profile(profile)
        self.context.switch("desktop", source="manual")

    def export_json(self, path: str | Path, names: list[str] | None = None) -> Path:
        selected = names or self.list_profiles()
        payload = {
            "igma_profile_bundle": 1,
            "profiles": [self.get(name).to_dict() for name in selected],
        }
        path = Path(path)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path

    def import_json(self, path: str | Path) -> list[str]:
        """Import a bundle (or single profile). All-or-nothing validation."""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "profiles" in raw:
            items = raw["profiles"]
            if raw.get("igma_profile_bundle") != 1:
                raise ValidationError("Unsupported profile bundle version")
        else:
            items = [raw]
        if not isinstance(items, list) or not items:
            raise ValidationError("No profiles found in file")
        validated = [validate_profile(item) for item in items]  # validate all first
        imported = []
        for data in validated:
            self.context.add_profile(Profile.from_dict(data))
            imported.append(data["name"])
        logger.info("Imported profiles: %s", imported)
        return imported
