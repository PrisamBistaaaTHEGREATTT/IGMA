"""IGMA application orchestrator.

Pipeline (vision thread): camera → hand tracker → classifier (+swipe) →
context engine → dispatcher → controllers. ``process_landmarks`` is the
testable core; the camera loop and global hotkeys are thin, guarded shells.
Emergency stop: F8 disables gesture actions (and releases any drag),
F9 reactivates. The overlay button calls the same methods.
"""

from __future__ import annotations

import enum
import logging
import threading
import time
from typing import Any, Callable

from igma.analytics.gesture_statistics import GestureStatistics
from igma.analytics.performance_monitor import PerformanceMonitor
from igma.config.settings_manager import SettingsManager
from igma.core.camera_manager import CameraError, CameraManager
from igma.core.event_manager import EventManager
from igma.core.gesture_classifier import (
    INDEX_TIP,
    Gesture,
    SwipeDetector,
    classify,
)
from igma.core.gesture_context import ContextEngine
from igma.core.gesture_dispatcher import GestureDispatcher
from igma.interactions.drawing_controller import DrawingController
from igma.interactions.keyboard_controller import KeyboardController
from igma.interactions.media_controller import MediaController
from igma.interactions.mouse_controller import CursorMapper, MouseController
from igma.interactions.scroll_controller import ScrollController
from igma.interactions.window_controller import WindowController
from igma.platform.windows_adapter import WindowsAdapter
from igma.studio.gesture_profiles import ProfileStore

logger = logging.getLogger(__name__)


class CameraState(enum.Enum):
    """Camera startup state machine: STOPPED -> STARTING -> RUNNING | ERROR."""

    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    ERROR = "error"


class IgmaApp:
    def __init__(
        self,
        settings: SettingsManager | None = None,
        *,
        mouse: MouseController | None = None,
        keyboard: KeyboardController | None = None,
        analytics_storage: Any | None = None,
    ) -> None:
        self.settings = settings or SettingsManager()
        self.events = EventManager()
        self.context = ContextEngine()
        self.profiles = ProfileStore(self.context)
        self.statistics = GestureStatistics()
        self.performance = PerformanceMonitor()
        self.analytics_storage = analytics_storage

        cursor_cfg = self.settings.get("cursor", {})
        self.mouse = mouse or MouseController(
            mapper=CursorMapper(
                sensitivity=cursor_cfg.get("sensitivity", 1.0),
                smoothing=cursor_cfg.get("smoothing", 0.35),
                dead_zone_px=cursor_cfg.get("dead_zone_px", 2.0),
                active_left=cursor_cfg.get("active_left", 0.15),
                active_top=cursor_cfg.get("active_top", 0.15),
                active_right=cursor_cfg.get("active_right", 0.85),
                active_bottom=cursor_cfg.get("active_bottom", 0.85),
            )
        )
        self.keyboard = keyboard or KeyboardController()
        self.media = MediaController(self.keyboard)
        self.windows = WindowController()
        self.windows_adapter = WindowsAdapter(self.keyboard)
        self.drawing = DrawingController()
        self.scroll = ScrollController(
            self.mouse.backend,
            gain=self.settings.get("scroll_gain", 40.0),
            invert=bool(self.settings.get("scroll_invert", False)),
        )
        self.swipe = SwipeDetector()
        self.dispatcher = GestureDispatcher(
            self.context,
            self._execute,
            min_confidence=float(self.settings.get("min_confidence", 0.55)),
            on_emergency_release=self.mouse.release_drag,
            on_event=self._on_gesture_event,
        )
        self.paused = False
        self.camera_state = CameraState.STOPPED
        self.camera_error: str | None = None
        self._state_lock = threading.Lock()
        self.current_gesture = Gesture.NONE
        self.current_confidence = 0.0
        self._last_tip: tuple[float, float] | None = None
        self._last_cursor: tuple[int, int] = (0, 0)
        self._pinching = False
        self._now = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._hotkey_listener = None
        start_mode = self.settings.get("start_mode", "desktop")
        if start_mode in self.context.profiles:
            self.context.switch(start_mode, source="manual")

    # -- state ----------------------------------------------------------
    @property
    def camera_connected(self) -> bool:
        """True only in RUNNING (camera open AND first frame captured)."""
        return self.camera_state is CameraState.RUNNING

    def _set_camera_state(self, state: CameraState, error: str | None = None) -> None:
        with self._state_lock:
            previous = self.camera_state
            self.camera_state = state
            self.camera_error = error if state is CameraState.ERROR else None
        logger.info("[camera] state %s -> %s%s", previous.value, state.value,
                    f" error={error}" if error else "")
        self.events.publish("camera_state", state.value)
        self.events.publish("camera", state is CameraState.RUNNING)

    @property
    def mode(self) -> str:
        return self.context.active_mode

    def switch_mode(self, mode: str) -> bool:
        ok = self.context.switch(mode, source="manual")
        if ok:
            self.statistics.record_context_switch()
            self.events.publish("mode_changed", mode)
        return ok

    def emergency_stop(self) -> None:
        self.dispatcher.emergency_stop()
        self.events.publish("emergency_stop", True)

    def reactivate(self) -> None:
        self.dispatcher.reactivate()
        self.events.publish("emergency_stop", False)

    def _on_gesture_event(self, gesture: str, accepted: bool) -> None:
        self.statistics.record(gesture, accepted, self.current_confidence)
        if self.analytics_storage is not None and self.settings.get("analytics_enabled", True):
            try:
                self.analytics_storage.record_event(
                    gesture, accepted, self.current_confidence, self.mode
                )
            except Exception:  # noqa: BLE001
                logger.exception("Analytics storage write failed")

    # -- pipeline core (testable without camera/GUI) --------------------
    def process_landmarks(self, landmarks, timestamp: float | None = None) -> str | None:
        """Run one frame of landmarks through the full pipeline."""
        now = time.monotonic() if timestamp is None else timestamp
        self._now = now
        started = time.perf_counter()
        self.performance.record_frame(now)
        result = classify(
            landmarks, pinch_threshold=float(self.settings.get("pinch_threshold", 0.35))
        )
        gesture = result.gesture
        if landmarks and len(landmarks) >= 21:
            tip = landmarks[INDEX_TIP]
            self._last_tip = (tip[0], tip[1])
            swipe = self.swipe.update(tip[0], tip[1], now)
            # A swipe overrides the static pose unless the user is pinching.
            if swipe is not None and gesture is not Gesture.PINCH:
                gesture = swipe
            self._pinching = gesture is Gesture.PINCH
        else:
            self._pinching = False
            self.swipe.reset()
            self.scroll.reset()
            self.drawing.end_stroke()
            if self.mouse.pinch.state != "idle":
                self.mouse.pinch_update(False, self._last_cursor, now)
        self.current_gesture = gesture
        self.current_confidence = result.confidence if gesture is not Gesture.NONE else 0.0
        action = None
        if not self.paused:
            action = self.dispatcher.process(gesture, result.confidence, now)
        # Pinch release must reach the state machine even when the pose changed.
        if not self._pinching and self.mouse.pinch.state != "idle":
            self.mouse.pinch_update(False, self._last_cursor, now)
        self.statistics.record_latency((time.perf_counter() - started) * 1000)
        self.events.publish(
            "gesture",
            {"gesture": gesture.value, "confidence": result.confidence,
             "mode": self.mode, "action": action},
        )
        return action

    def _execute(self, action: str, gesture: Gesture, confidence: float) -> bool:
        tip = self._last_tip or (0.5, 0.5)
        try:
            if action == "mouse:move":
                self._last_cursor = self.mouse.move(*tip)
            elif action == "mouse:click_drag":
                self._last_cursor = self.mouse.move(*tip)
                self.mouse.pinch_update(True, self._last_cursor, self._now)
            elif action == "mouse:click":
                self._last_cursor = self.mouse.move(*tip)
                self.mouse.click()
            elif action == "mouse:right_click":
                self.mouse.right_click()
            elif action == "mouse:scroll":
                self.scroll.update(tip[1])
            elif action.startswith("shortcut:"):
                return self.keyboard.execute(action[len("shortcut:"):])
            elif action == "system:show_desktop":
                return self.windows_adapter.show_desktop()
            elif action == "system:pause_toggle":
                self.paused = not self.paused
                self.events.publish("paused", self.paused)
            elif action.startswith("media:"):
                return bool(getattr(self.media, action[len("media:"):])())
            elif action == "draw:stroke":
                self.drawing.draw_point(*tip)
            elif action == "draw:pen_toggle":
                self.drawing.toggle_pen()
            elif action == "draw:cycle_tool":
                self.drawing.cycle_tool()
            elif action == "draw:clear":
                self.drawing.clear()
            elif action == "draw:undo":
                self.drawing.undo()
            elif action == "draw:redo":
                self.drawing.redo()
            elif action.startswith("context:"):
                self.statistics.record_context_switch()
                self.events.publish("mode_changed", self.mode)
            elif action.startswith("window:"):
                return self._window_action(action)
            else:  # pragma: no cover - validator prevents this
                logger.warning("Unhandled action %r", action)
                return False
            return True
        except Exception:  # noqa: BLE001 - one bad action must not kill the loop
            logger.exception("Action %r failed", action)
            return False

    def _window_action(self, action: str) -> bool:
        width = self.mouse.mapper.screen_width
        height = self.mouse.mapper.screen_height
        if action == "window:maximize":
            return self.windows.maximize_active()
        if action == "window:restore":
            return self.windows.restore_active()
        if action in ("window:snap_left", "window:snap_right"):
            region = action.rsplit("_", 1)[1]
            self.windows.snap_active(region, width, height)
            return True
        return False

    # -- camera thread ----------------------------------------------------
    def run_camera(self, on_error: Callable[[str], None] | None = None,
                   camera_factory=None, tracker_factory=None) -> None:
        """Blocking camera loop; run in a thread via start().

        RUNNING is only set after the camera opened AND delivered its first
        frame (CameraManager.open validates that). Any failure lands in
        ERROR with the message published — nothing is swallowed.
        """
        from igma.core.hand_tracker import HandTracker

        camera = (camera_factory or (lambda: CameraManager(
            index=int(self.settings.get("camera_index", 0)),
            width=int(self.settings.get("camera_width", 1280)),
            height=int(self.settings.get("camera_height", 720)),
        )))()
        tracker = (tracker_factory or HandTracker)()
        frames_seen = 0
        last_preview = 0.0
        try:
            logger.info("[camera] stage=thread-start thread=%s index=%s",
                        threading.current_thread().name,
                        getattr(camera, "index", "?"))
            camera.open()  # raises unless a real first frame was captured
            tracker_ready = getattr(tracker, "_ensure", None)
            if callable(tracker_ready):
                tracker_ready()  # fail fast on tracker/API problems too
            self._set_camera_state(CameraState.RUNNING)
            for frame in camera.frames():
                if self._stop.is_set():
                    break
                frames_seen += 1
                now = time.monotonic()
                if now - last_preview >= 0.1:  # ~10 fps preview for the UI
                    last_preview = now
                    self.events.publish("frame", frame)
                landmarks = tracker.process(frame)
                self.process_landmarks(landmarks)
            logger.info("[camera] stage=loop-exit frames=%d stop=%s",
                        frames_seen, self._stop.is_set())
            if not self._stop.is_set() and frames_seen == 0:
                raise CameraError("Camera opened but delivered no frames.")
            self._set_camera_state(CameraState.STOPPED)
        except Exception as exc:  # noqa: BLE001 - surface EVERY startup failure
            message = str(exc) or f"{type(exc).__name__} during camera startup"
            logger.exception("[camera] stage=failed error=%s: %s",
                             type(exc).__name__, message)
            self._set_camera_state(CameraState.ERROR, message)
            if on_error:
                on_error(message)
            self.events.publish("error", message)
        finally:
            try:
                tracker.close()
            finally:
                camera.close()
                self.mouse.release_drag()

    def start(self, on_error: Callable[[str], None] | None = None) -> bool:
        """Begin camera startup. Returns False if already starting/running."""
        if self.camera_state in (CameraState.STARTING, CameraState.RUNNING):
            logger.info("[camera] start ignored; state=%s", self.camera_state.value)
            return False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._stop.clear()
        self._set_camera_state(CameraState.STARTING)
        self._thread = threading.Thread(
            target=self.run_camera, args=(on_error,), name="igma-vision", daemon=True
        )
        self._thread.start()
        logger.info("[camera] stage=thread-launched name=igma-vision alive=%s",
                    self._thread.is_alive())
        self.start_hotkeys()
        return True

    def stop(self) -> None:
        self._stop.set()
        self.mouse.release_drag()
        if self._thread:
            self._thread.join(timeout=3.0)
            if self._thread.is_alive():
                logger.warning("[camera] vision thread did not exit within 3s")
            self._thread = None
        if self.camera_state is not CameraState.ERROR:
            self._set_camera_state(CameraState.STOPPED)
        self.stop_hotkeys()

    # -- global hotkeys (F8/F9 + mode keys) -------------------------------
    def start_hotkeys(self) -> bool:
        """Register global hotkeys via pynput if available; False otherwise."""
        try:
            from pynput import keyboard as pynput_keyboard  # type: ignore
        except ImportError:
            logger.warning("pynput not installed; F8/F9 hotkeys unavailable "
                           "(overlay emergency button still works)")
            return False
        hotkeys_cfg = self.settings.get("hotkeys", {})
        mapping = {
            f"<{hotkeys_cfg.get('emergency_stop', 'f8')}>": self.emergency_stop,
            f"<{hotkeys_cfg.get('reactivate', 'f9')}>": self.reactivate,
            f"<{hotkeys_cfg.get('mode_desktop', 'f5')}>": lambda: self.switch_mode("desktop"),
            f"<{hotkeys_cfg.get('mode_presentation', 'f6')}>": lambda: self.switch_mode("presentation"),
            f"<{hotkeys_cfg.get('mode_drawing', 'f7')}>": lambda: self.switch_mode("drawing"),
            f"<{hotkeys_cfg.get('mode_media', 'f10')}>": lambda: self.switch_mode("media"),
        }
        self._hotkey_listener = pynput_keyboard.GlobalHotKeys(mapping)
        self._hotkey_listener.start()
        return True

    def stop_hotkeys(self) -> None:
        if self._hotkey_listener is not None:
            self._hotkey_listener.stop()
            self._hotkey_listener = None
