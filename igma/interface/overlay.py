"""Floating overlay: compact, always-on-top, draggable, real state only."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class Overlay(QWidget):
    def __init__(self, app, parent=None) -> None:
        super().__init__(parent)
        self.app = app
        self._drag_offset = None
        self.setWindowTitle("IGMA")
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if app.settings.get("overlay.always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setWindowOpacity(float(app.settings.get("overlay.opacity", 0.92)))
        self.setFixedWidth(250)

        self.status_label = QLabel("Camera: off")
        self.mode_label = QLabel("Mode: desktop")
        self.gesture_label = QLabel("Gesture: —")
        self.confidence_bar = QProgressBar()
        self.confidence_bar.setRange(0, 100)
        self.confidence_bar.setFormat("confidence %p%")
        stop_button = QPushButton("■ Emergency stop (F8)")
        stop_button.setObjectName("danger")
        stop_button.clicked.connect(self._toggle_stop)
        self.stop_button = stop_button
        hide_button = QPushButton("Hide")
        hide_button.clicked.connect(self.hide)

        layout = QVBoxLayout(self)
        for widget in (self.status_label, self.mode_label, self.gesture_label,
                       self.confidence_bar):
            layout.addWidget(widget)
        row = QHBoxLayout()
        row.addWidget(stop_button)
        row.addWidget(hide_button)
        layout.addLayout(row)
        x, y = app.settings.get("overlay.x"), app.settings.get("overlay.y")
        if isinstance(x, int) and isinstance(y, int):
            self.move(x, y)

    def _toggle_stop(self) -> None:
        if self.app.dispatcher.emergency_stopped:
            self.app.reactivate()
        else:
            self.app.emergency_stop()
        self.refresh()

    def refresh(self) -> None:
        app = self.app
        camera = "connected" if app.camera_connected else "off"
        control = "STOPPED" if app.dispatcher.emergency_stopped else (
            "paused" if app.paused else "active")
        self.status_label.setText(f"Camera: {camera} · Control: {control}")
        self.mode_label.setText(f"Mode: {app.mode}")
        self.gesture_label.setText(f"Gesture: {app.current_gesture.value}")
        self.confidence_bar.setValue(int(app.current_confidence * 100))
        self.stop_button.setText(
            "▶ Reactivate (F9)" if app.dispatcher.emergency_stopped
            else "■ Emergency stop (F8)")

    # Draggable frameless window; position persists in settings.
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        self.app.settings.set("overlay.x", self.x())
        self.app.settings.set("overlay.y", self.y())
        self.app.settings.save()
