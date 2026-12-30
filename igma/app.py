"""IGMA application orchestrator.

Pipeline (vision thread): camera → hand tracker → classifier (+swipe) →
context engine → dispatcher → controllers. ``process_landmarks`` is the
testable core; the camera loop and global hotkeys are thin, guarded shells.
Emergency stop: F8 disables gesture actions (and releases any drag),
F9 reactivates. The overlay button calls the same methods.
"""

from __future__ import annotations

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
        self.camera_connected = False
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
    def run_camera(self, on_error: Callable[[str], None] | None = None) -> None:
        """Blocking camera loop; run in a thread via start()."""
        from igma.core.hand_tracker import HandTracker, TrackerError

        camera = CameraManager(
            index=int(self.settings.get("camera_index", 0)),
            width=int(self.settings.get("camera_width", 1280)),
            height=int(self.settings.get("camera_height", 720)),
        )
        tracker = HandTracker()
        try:
            camera.open()
            self.camera_connected = True
            self.events.publish("camera", True)
            for frame in camera.frames():
                if self._stop.is_set():
                    break
                landmarks = tracker.process(frame)
                self.process_landmarks(landmarks)
        except (CameraError, TrackerError) as exc:
            logger.error("%s", exc)
            if on_error:
                on_error(str(exc))
            self.events.publish("error", str(exc))
        finally:
            self.camera_connected = False
            self.events.publish("camera", False)
            tracker.close()
            camera.close()
            self.mouse.release_drag()

    def start(self, on_error: Callable[[str], None] | None = None) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self.run_camera, args=(on_error,), name="igma-vision", daemon=True
        )
        self._thread.start()
        self.start_hotkeys()

    def stop(self) -> None:
        self._stop.set()
        self.mouse.release_drag()
        if self._thread:
            self._thread.join(timeout=3.0)
            self._thread = None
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
