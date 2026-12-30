"""Gesture Studio page: view/edit mappings, profiles, live test feedback."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from igma.core.gesture_classifier import Gesture
from igma.studio.gesture_validator import ValidationError, find_conflicts

ACTION_CHOICES = [
    "", "mouse:move", "mouse:click", "mouse:click_drag", "mouse:right_click",
    "mouse:scroll", "system:show_desktop", "system:pause_toggle",
    "media:volume_up", "media:volume_down", "media:mute_toggle",
    "media:play_pause", "media:next_track", "media:previous_track",
    "draw:stroke", "draw:pen_toggle", "draw:cycle_tool", "draw:clear",
    "draw:undo", "draw:redo", "window:maximize", "window:restore",
    "window:snap_left", "window:snap_right", "context:desktop",
    "context:presentation", "context:drawing", "context:media",
]


class GestureStudioWidget(QWidget):
    def __init__(self, app, parent=None) -> None:
        super().__init__(parent)
        self.app = app
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Profile:"))
        self.profile_combo = QComboBox()
        self.profile_combo.currentTextChanged.connect(self._load_profile)
        top.addWidget(self.profile_combo)
        for label, slot in (
            ("New profile", self._new_profile),
            ("Delete profile", self._delete_profile),
            ("Import…", self._import),
            ("Export…", self._export),
            ("Restore defaults", self._restore),
        ):
            button = QPushButton(label)
            button.clicked.connect(slot)
            top.addWidget(button)
        layout.addLayout(top)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Gesture", "Action"])
        layout.addWidget(self.table)
        save = QPushButton("Save mappings")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        layout.addWidget(save)
        self.feedback = QLabel("Live test: show a gesture to the camera.")
        self.feedback.setObjectName("muted")
        layout.addWidget(self.feedback)
        self.refresh_profiles()

    # -- data -----------------------------------------------------------
    def refresh_profiles(self) -> None:
        current = self.profile_combo.currentText()
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItems(self.app.profiles.list_profiles())
        if current:
            self.profile_combo.setCurrentText(current)
        self.profile_combo.blockSignals(False)
        self._load_profile(self.profile_combo.currentText())

    def _load_profile(self, name: str) -> None:
        if not name:
            return
        mappings = self.app.profiles.get(name).mappings
        gestures = [g.value for g in Gesture if g is not Gesture.NONE]
        self.table.setRowCount(len(gestures))
        for row, gesture in enumerate(gestures):
            self.table.setItem(row, 0, QTableWidgetItem(gesture))
            combo = QComboBox()
            combo.setEditable(True)  # allows shortcut:alt+tab etc.
            combo.addItems(ACTION_CHOICES)
            combo.setCurrentText(mappings.get(gesture, ""))
            self.table.setCellWidget(row, 1, combo)

    def _save(self) -> None:
        name = self.profile_combo.currentText()
        mappings: dict[str, str] = {}
        for row in range(self.table.rowCount()):
            gesture = self.table.item(row, 0).text()
            action = self.table.cellWidget(row, 1).currentText().strip()
            if action:
                mappings[gesture] = action
        conflicts = find_conflicts(mappings)
        try:
            profile = self.app.profiles.get(name)
            from igma.studio.gesture_validator import validate_profile

            validate_profile({**profile.to_dict(), "mappings": mappings})
        except ValidationError as exc:
            QMessageBox.warning(self, "Invalid mapping", str(exc))
            return
        profile.mappings = mappings
        message = f"Saved {len(mappings)} mappings to '{name}'."
        if conflicts:
            message += "\n\nConflicts:\n" + "\n".join(conflicts)
        QMessageBox.information(self, "Gesture Studio", message)

    def _new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New profile", "Profile name:")
        if ok and name.strip():
            try:
                base = self.app.profiles.get(self.profile_combo.currentText())
                self.app.profiles.create(name.strip(), dict(base.mappings))
                self.refresh_profiles()
                self.profile_combo.setCurrentText(name.strip())
            except ValidationError as exc:
                QMessageBox.warning(self, "Invalid profile", str(exc))

    def _delete_profile(self) -> None:
        name = self.profile_combo.currentText()
        if not self.app.profiles.delete(name):
            QMessageBox.information(self, "Gesture Studio",
                                    "Built-in modes cannot be deleted.")
            return
        self.refresh_profiles()

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import profiles", "", "JSON (*.json)")
        if not path:
            return
        try:
            imported = self.app.profiles.import_json(path)
            QMessageBox.information(self, "Import", f"Imported: {', '.join(imported)}")
            self.refresh_profiles()
        except Exception as exc:  # noqa: BLE001 - surface validation errors
            QMessageBox.warning(self, "Import failed", str(exc))

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export profiles", "igma-profiles.json",
                                              "JSON (*.json)")
        if path:
            self.app.profiles.export_json(path)
            QMessageBox.information(self, "Export", f"Saved to {path}")

    def _restore(self) -> None:
        self.app.profiles.restore_defaults()
        self.refresh_profiles()

    def show_live_gesture(self, gesture: str, confidence: float, action: str | None) -> None:
        self.feedback.setText(
            f"Live test: {gesture} ({confidence:.0%})"
            + (f" → {action}" if action else " → no action in this mode"))
