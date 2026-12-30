"""Settings page: sensitivity, dead zone, confidence, overlay, persistence."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


def _slider(low: int, high: int, value: int) -> QSlider:
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(low, high)
    slider.setValue(value)
    return slider


class SettingsWidget(QWidget):
    def __init__(self, app, parent=None) -> None:
        super().__init__(parent)
        self.app = app
        s = app.settings
        form = QFormLayout()
        self.camera_spin = QSpinBox()
        self.camera_spin.setRange(0, 10)
        self.camera_spin.setValue(int(s.get("camera_index", 0)))
        form.addRow("Camera index", self.camera_spin)
        self.sensitivity = _slider(20, 300, int(s.get("cursor.sensitivity", 1.0) * 100))
        form.addRow("Cursor sensitivity", self.sensitivity)
        self.smoothing = _slider(1, 100, int(s.get("cursor.smoothing", 0.35) * 100))
        form.addRow("Cursor smoothing", self.smoothing)
        self.dead_zone = _slider(0, 30, int(s.get("cursor.dead_zone_px", 2.0)))
        form.addRow("Dead zone (px)", self.dead_zone)
        self.confidence = _slider(0, 100, int(s.get("min_confidence", 0.55) * 100))
        form.addRow("Min. gesture confidence", self.confidence)
        self.opacity = _slider(10, 100, int(s.get("overlay.opacity", 0.92) * 100))
        form.addRow("Overlay opacity", self.opacity)
        self.analytics_check = QCheckBox("Store local analytics (SQLite, never uploaded)")
        self.analytics_check.setChecked(bool(s.get("analytics_enabled", True)))
        form.addRow(self.analytics_check)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        note = QLabel("Hotkeys: F8 emergency stop · F9 reactivate · "
                      "F5 desktop · F6 presentation · F7 drawing · F10 media")
        note.setObjectName("muted")
        layout.addWidget(note)
        save = QPushButton("Save settings")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        layout.addWidget(save)
        layout.addStretch()

    def _save(self) -> None:
        s = self.app.settings
        s.set("camera_index", self.camera_spin.value())
        s.set("cursor.sensitivity", self.sensitivity.value() / 100)
        s.set("cursor.smoothing", self.smoothing.value() / 100)
        s.set("cursor.dead_zone_px", float(self.dead_zone.value()))
        s.set("min_confidence", self.confidence.value() / 100)
        s.set("overlay.opacity", self.opacity.value() / 100)
        s.set("analytics_enabled", self.analytics_check.isChecked())
        path = s.save()
        # Apply live where possible.
        mapper = self.app.mouse.mapper
        mapper.sensitivity = s.get("cursor.sensitivity")
        mapper.smoothing = s.get("cursor.smoothing")
        mapper.dead_zone_px = s.get("cursor.dead_zone_px")
        self.app.dispatcher.min_confidence = s.get("min_confidence")
        QMessageBox.information(self, "Settings", f"Saved to {path}")
