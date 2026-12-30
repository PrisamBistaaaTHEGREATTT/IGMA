"""IGMA dashboard: nine sections, every control wired to real logic.

Overview · Gesture Studio · Context Manager · System Controls ·
Air Drawing · Spatial Window Control · Analytics · Calibration · Settings.
Analytics and status show measured state only — "no data yet" when empty.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from igma import __version__
from igma.interface.context_manager_ui import ContextManagerWidget
from igma.interface.gesture_studio import GestureStudioWidget
from igma.interface.overlay import Overlay
from igma.interface.settings import SettingsWidget
from igma.interface.theme import BLUE, MUTED, STYLESHEET, VIOLET
from igma.platform.system_capabilities import capability_report
from igma.studio.calibration import calibrate

logger = logging.getLogger(__name__)
SECTIONS = [
    "Overview", "Gesture Studio", "Context Manager", "System Controls",
    "Air Drawing", "Spatial Window Control", "Analytics", "Calibration",
    "Settings",
]


class _Bridge(QObject):
    """Marshals vision-thread events onto the Qt thread."""

    gesture = Signal(str, float, object)
    error = Signal(str)
    camera_state = Signal(str)
    frame = Signal(object)


class BarChart(QWidget):
    """Tiny real-data bar chart (gesture counts). Empty = labelled empty."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.data: dict[str, int] = {}
        self.setMinimumHeight(160)

    def set_data(self, data: dict[str, int]) -> None:
        self.data = data
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        if not self.data:
            painter.setPen(QColor(MUTED))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             "No gesture data yet — start the camera and gesture.")
            return
        items = sorted(self.data.items(), key=lambda kv: -kv[1])[:8]
        peak = max(v for _, v in items)
        slot = self.width() // max(len(items), 1)
        for i, (name, value) in enumerate(items):
            height = int((self.height() - 40) * value / peak)
            x = i * slot + 8
            painter.fillRect(x, self.height() - 24 - height, slot - 16, height,
                             QColor(BLUE if i % 2 == 0 else VIOLET))
            painter.setPen(QColor(MUTED))
            painter.drawText(x, self.height() - 6, name[:12])
            painter.drawText(x, self.height() - 28 - height, str(value))


class DrawingCanvas(QWidget):
    """Renders the real stroke model from DrawingController."""

    def __init__(self, drawing, parent=None) -> None:
        super().__init__(parent)
        self.drawing = drawing
        self.setMinimumHeight(320)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(10, 12, 20))
        for stroke in self.drawing.strokes:
            colour = QColor(10, 12, 20) if stroke.tool == "eraser" else QColor(*stroke.color)
            pen = QPen(colour, max(stroke.width, 1))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            points = [(x * self.width(), y * self.height()) for x, y in stroke.points]
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                painter.drawLine(int(x0), int(y0), int(x1), int(y1))


class Dashboard(QMainWindow):
    def __init__(self, app) -> None:
        super().__init__()
        self.app = app
        self.setWindowTitle(f"IGMA V3 — Iron Gesture Mouse Agent ({__version__})")
        self.resize(1180, 760)
        self.setStyleSheet(STYLESHEET)
        self.overlay = Overlay(app)
        self._bridge = _Bridge()
        self._bridge.gesture.connect(self._on_gesture)
        self._bridge.error.connect(self._on_camera_error)
        self._bridge.camera_state.connect(self._on_camera_state)
        self._bridge.frame.connect(self._on_frame)
        app.events.subscribe(
            "gesture",
            lambda _e, p: self._bridge.gesture.emit(p["gesture"], p["confidence"], p["action"]),
        )
        app.events.subscribe("error", lambda _e, msg: self._bridge.error.emit(str(msg)))
        app.events.subscribe(
            "camera_state", lambda _e, state: self._bridge.camera_state.emit(str(state)))
        app.events.subscribe("frame", lambda _e, frame: self._bridge.frame.emit(frame))

        self.nav = QListWidget()
        self.nav.addItems(SECTIONS)
        self.nav.setFixedWidth(210)
        self.stack = QStackedWidget()
        self.pages = {
            "Overview": self._overview_page(),
            "Gesture Studio": GestureStudioWidget(app),
            "Context Manager": ContextManagerWidget(app),
            "System Controls": self._system_page(),
            "Air Drawing": self._drawing_page(),
            "Spatial Window Control": self._window_page(),
            "Analytics": self._analytics_page(),
            "Calibration": self._calibration_page(),
            "Settings": SettingsWidget(app),
        }
        for name in SECTIONS:
            self.stack.addWidget(self.pages[name])
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addWidget(self.nav)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(250)

    # -- pages ------------------------------------------------------------
    def _overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("IGMA — Universal Gesture Interaction Platform")
        title.setObjectName("title")
        layout.addWidget(title)
        self.status_label = QLabel("Camera: off · Mode: desktop · Control: active")
        layout.addWidget(self.status_label)
        self.gesture_label = QLabel("Gesture: —")
        layout.addWidget(self.gesture_label)
        self.confidence_bar = QProgressBar()
        self.confidence_bar.setRange(0, 100)
        self.confidence_bar.setFormat("confidence %p%")
        layout.addWidget(self.confidence_bar)
        self.perf_label = QLabel("Performance: no data yet")
        self.perf_label.setObjectName("muted")
        layout.addWidget(self.perf_label)
        self.preview_label = QLabel("Camera preview — off")
        self.preview_label.setMinimumHeight(240)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setObjectName("muted")
        layout.addWidget(self.preview_label)
        row = QHBoxLayout()
        self.start_button = QPushButton("Start camera")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self._toggle_camera)
        row.addWidget(self.start_button)
        overlay_button = QPushButton("Show/hide overlay")
        overlay_button.clicked.connect(
            lambda: self.overlay.hide() if self.overlay.isVisible() else self.overlay.show())
        row.addWidget(overlay_button)
        stop = QPushButton("■ Emergency stop (F8)")
        stop.setObjectName("danger")
        stop.clicked.connect(self.app.emergency_stop)
        row.addWidget(stop)
        reactivate = QPushButton("▶ Reactivate (F9)")
        reactivate.clicked.connect(self.app.reactivate)
        row.addWidget(reactivate)
        layout.addLayout(row)
        caps = capability_report()
        missing = [k for k, v in caps["features"].items() if not v]
        caps_label = QLabel(
            "Capabilities: " + (", ".join(f"{k} ✓" for k, v in caps["features"].items() if v)
                                 or "none yet")
            + ("\nUnavailable here: " + ", ".join(missing) if missing else ""))
        caps_label.setObjectName("muted")
        caps_label.setWordWrap(True)
        layout.addWidget(caps_label)
        layout.addStretch()
        return page

    def _system_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("System controls (media keys; brightness if supported)"))
        grid = QGridLayout()
        actions = [
            ("Volume +", lambda: self.app.media.volume_up()),
            ("Volume −", lambda: self.app.media.volume_down()),
            ("Mute / unmute", lambda: self.app.media.mute_toggle()),
            ("Play / pause", lambda: self.app.media.play_pause()),
            ("Next track", lambda: self.app.media.next_track()),
            ("Previous track", lambda: self.app.media.previous_track()),
        ]
        for i, (label, fn) in enumerate(actions):
            button = QPushButton(label)
            button.clicked.connect(lambda _=False, f=fn: self._guarded(f))
            grid.addWidget(button, i // 3, i % 3)
        layout.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(QLabel("Brightness %"))
        self.brightness_spin = QSpinBox()
        self.brightness_spin.setRange(0, 100)
        self.brightness_spin.setValue(70)
        row.addWidget(self.brightness_spin)
        apply_button = QPushButton("Apply brightness")
        apply_button.clicked.connect(
            lambda: self._guarded(
                lambda: self.app.media.set_brightness(self.brightness_spin.value())))
        row.addWidget(apply_button)
        layout.addLayout(row)
        layout.addStretch()
        return page

    def _drawing_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.canvas = DrawingCanvas(self.app.drawing)
        layout.addWidget(self.canvas)
        self.tool_label = QLabel()
        layout.addWidget(self.tool_label)
        row = QHBoxLayout()
        for label, fn in (
            ("Drawing mode", lambda: self.app.switch_mode("drawing")),
            ("Cycle tool/colour", lambda: self.app.drawing.cycle_tool()),
            ("Pen up/down", lambda: self.app.drawing.toggle_pen()),
            ("Undo", lambda: self.app.drawing.undo()),
            ("Redo", lambda: self.app.drawing.redo()),
            ("Clear", lambda: self.app.drawing.clear()),
            ("Export PNG…", self._export_drawing),
        ):
            button = QPushButton(label)
            button.clicked.connect(lambda _=False, f=fn: (f(), self._refresh_drawing()))
            row.addWidget(button)
        layout.addLayout(row)
        brush_row = QHBoxLayout()
        brush_row.addWidget(QLabel("Brush size"))
        brush = QSlider(Qt.Orientation.Horizontal)
        brush.setRange(1, 40)
        brush.setValue(self.app.drawing.brush_width)
        brush.valueChanged.connect(self.app.drawing.set_brush_width)
        brush_row.addWidget(brush)
        layout.addLayout(brush_row)
        self._refresh_drawing()
        return page

    def _window_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Window control is explicitly armed to prevent accidental moves. "
            "Requires pygetwindow on Windows; unsupported sessions show a clear error.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.arm_button = QPushButton("Arm window control")
        self.arm_button.setCheckable(True)
        self.arm_button.toggled.connect(self._toggle_arm)
        layout.addWidget(self.arm_button)
        grid = QGridLayout()
        width = self.app.mouse.mapper.screen_width
        height = self.app.mouse.mapper.screen_height
        actions = [
            ("Maximize", lambda: self.app.windows.maximize_active()),
            ("Restore", lambda: self.app.windows.restore_active()),
            ("Snap left", lambda: self.app.windows.snap_active("left", width, height)),
            ("Snap right", lambda: self.app.windows.snap_active("right", width, height)),
            ("Snap top", lambda: self.app.windows.snap_active("top", width, height)),
            ("Snap bottom", lambda: self.app.windows.snap_active("bottom", width, height)),
        ]
        for i, (label, fn) in enumerate(actions):
            button = QPushButton(label)
            button.clicked.connect(lambda _=False, f=fn: self._guarded(f))
            grid.addWidget(button, i // 3, i % 3)
        layout.addLayout(grid)
        layout.addStretch()
        return page

    def _analytics_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.analytics_label = QLabel("No gesture data yet.")
        self.analytics_label.setWordWrap(True)
        layout.addWidget(self.analytics_label)
        self.chart = BarChart()
        layout.addWidget(self.chart)
        note = QLabel("Analytics are local only. Camera footage is never stored or uploaded.")
        note.setObjectName("muted")
        layout.addWidget(note)
        layout.addStretch()
        return page

    def _calibration_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        instructions = QLabel(
            "1) Start the camera.  2) Click 'Collect reach samples', then trace the "
            "comfortable area your hand can reach for a few seconds.  "
            "3) Click 'Apply calibration'. Values are saved to settings.")
        instructions.setWordWrap(True)
        layout.addWidget(instructions)
        self._calib_samples: list[tuple[float, float]] = []
        self._collecting = False
        self.calib_status = QLabel("Samples: 0")
        layout.addWidget(self.calib_status)
        collect = QPushButton("Collect reach samples")
        collect.setCheckable(True)
        collect.toggled.connect(self._toggle_collect)
        layout.addWidget(collect)
        apply_button = QPushButton("Apply calibration")
        apply_button.setObjectName("primary")
        apply_button.clicked.connect(self._apply_calibration)
        layout.addWidget(apply_button)
        layout.addStretch()
        return page

    # -- behaviour ----------------------------------------------------------
    def _guarded(self, fn) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - show capability errors to the user
            QMessageBox.warning(self, "IGMA", str(exc))

    def _toggle_camera(self) -> None:
        # Button text is driven by the camera state machine (see
        # _on_camera_state), never set optimistically here.
        state = self.app.camera_state.value
        if state in ("starting", "running"):
            self.app.stop()
        else:
            self.app.start(on_error=lambda msg: self._bridge.error.emit(msg))
            self.overlay.show()

    def _on_camera_state(self, state: str) -> None:
        labels = {
            "stopped": ("Start camera", True),
            "starting": ("Starting camera… (click to cancel)", True),
            "running": ("Stop camera", True),
            "error": ("Retry camera", True),
        }
        text, enabled = labels.get(state, ("Start camera", True))
        self.start_button.setText(text)
        self.start_button.setEnabled(enabled)
        if state in ("stopped", "error"):
            self.preview_label.setText(
                "Camera preview — error (see message)" if state == "error"
                else "Camera preview — off")
            self.preview_label.clear()

    def _on_camera_error(self, msg: str) -> None:
        self._on_camera_state("error")
        QMessageBox.warning(self, "IGMA camera", msg)

    def _on_frame(self, frame) -> None:
        """Render a BGR numpy frame into the preview label (UI thread)."""
        try:
            from PySide6.QtGui import QImage, QPixmap

            height, width = frame.shape[:2]
            image = QImage(frame.data, width, height, frame.strides[0],
                           QImage.Format.Format_BGR888)
            pixmap = QPixmap.fromImage(image.copy()).scaled(
                self.preview_label.width(), 360,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            self.preview_label.setPixmap(pixmap)
        except Exception:  # noqa: BLE001 - preview must never break control
            logger.exception("Preview frame render failed")

    def _toggle_arm(self, armed: bool) -> None:
        if armed:
            self.app.windows.arm()
            self.arm_button.setText("Window control ARMED — click to disarm")
        else:
            self.app.windows.disarm()
            self.arm_button.setText("Arm window control")

    def _toggle_collect(self, collecting: bool) -> None:
        self._collecting = collecting
        if collecting:
            self._calib_samples = []

    def _apply_calibration(self) -> None:
        try:
            result = calibrate(
                self._calib_samples,
                screen_width=self.app.mouse.mapper.screen_width)
        except ValueError as exc:
            QMessageBox.warning(self, "Calibration", str(exc))
            return
        mapper = self.app.mouse.mapper
        mapper.active_left, mapper.active_top = result.active_left, result.active_top
        mapper.active_right, mapper.active_bottom = result.active_right, result.active_bottom
        mapper.dead_zone_px, mapper.sensitivity = result.dead_zone_px, result.sensitivity
        s = self.app.settings
        for key, value in (
            ("cursor.active_left", result.active_left),
            ("cursor.active_top", result.active_top),
            ("cursor.active_right", result.active_right),
            ("cursor.active_bottom", result.active_bottom),
            ("cursor.dead_zone_px", result.dead_zone_px),
            ("cursor.sensitivity", result.sensitivity),
        ):
            s.set(key, value)
        s.save()
        QMessageBox.information(self, "Calibration", f"Applied and saved: {result}")

    def _export_drawing(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export drawing", "igma-drawing.png",
                                              "PNG (*.png)")
        if path:
            out = self.app.drawing.export(Path(path))
            QMessageBox.information(self, "Air Drawing", f"Exported to {out}")

    def _refresh_drawing(self) -> None:
        d = self.app.drawing
        self.tool_label.setText(
            f"Tool: {d.tool} · Colour: {d.color_name} · Brush: {d.brush_width} · "
            f"Pen: {'down' if d.pen_down else 'up'} · Strokes: {len(d.strokes)}")
        self.canvas.update()

    def _on_gesture(self, gesture: str, confidence: float, action) -> None:
        if self._collecting and self.app._last_tip is not None:
            self._calib_samples.append(self.app._last_tip)
            self.calib_status.setText(f"Samples: {len(self._calib_samples)}")
        studio = self.pages["Gesture Studio"]
        if isinstance(studio, GestureStudioWidget):
            studio.show_live_gesture(gesture, confidence, action)
        if self.app.mode == "drawing":
            self._refresh_drawing()

    def _refresh(self) -> None:
        app = self.app
        control = "STOPPED (F9 to reactivate)" if app.dispatcher.emergency_stopped else (
            "paused" if app.paused else "active")
        self.status_label.setText(
            f"Camera: {app.camera_state.value} · "
            f"Mode: {app.mode} · Control: {control}")
        self.gesture_label.setText(f"Gesture: {app.current_gesture.value}")
        self.confidence_bar.setValue(int(app.current_confidence * 100))
        perf = app.performance.snapshot()
        stats = app.statistics.summary()
        fps = f"{perf['fps']:.0f}" if perf["fps"] else "—"
        latency = (f"{stats['average_latency_ms']:.1f} ms"
                   if stats["average_latency_ms"] is not None else "—")
        cpu = f"{perf['cpu_percent']:.0f}%" if perf["cpu_percent"] is not None else "n/a"
        mem = f"{perf['memory_mb']:.0f} MB" if perf["memory_mb"] else "n/a"
        self.perf_label.setText(
            f"Camera FPS: {fps} · Pipeline latency: {latency} · CPU: {cpu} · Memory: {mem}")
        if stats["total_recognised"] or stats["total_rejected"]:
            rate = stats["acceptance_rate"]
            self.analytics_label.setText(
                f"Recognised: {stats['total_recognised']} · Rejected/missed: "
                f"{stats['total_rejected']} · Acceptance: "
                f"{rate:.0%}" if rate is not None else "No gesture data yet.")
            self.chart.set_data(stats["by_gesture"])
        context_page = self.pages["Context Manager"]
        if isinstance(context_page, ContextManagerWidget):
            context_page.refresh()
        if self.overlay.isVisible():
            self.overlay.refresh()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.app.stop()
        self.overlay.close()
        super().closeEvent(event)


def launch(app) -> int:
    """Create the Qt application and run the dashboard (PySide6 required)."""
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 not installed. Run: pip install -r requirements.txt") from exc
    import sys

    qt_app = QApplication(sys.argv)
    window = Dashboard(app)
    window.show()
    return qt_app.exec()
