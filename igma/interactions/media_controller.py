"""System/media controls: volume, mute, playback, brightness (guarded)."""

from __future__ import annotations

import logging

from igma.interactions.keyboard_controller import KeyboardController

logger = logging.getLogger(__name__)


class UnsupportedCapability(RuntimeError):
    pass


class MediaController:
    """Media keys work on Windows/macOS/Linux desktops via the keyboard layer.

    Brightness needs the optional ``screen-brightness-control`` package and
    hardware support; absence raises UnsupportedCapability with guidance.
    """

    def __init__(self, keyboard: KeyboardController | None = None) -> None:
        self.keyboard = keyboard or KeyboardController()

    def volume_up(self, steps: int = 1) -> bool:
        return all(self.keyboard.press_key("volumeup") for _ in range(max(1, steps)))

    def volume_down(self, steps: int = 1) -> bool:
        return all(self.keyboard.press_key("volumedown") for _ in range(max(1, steps)))

    def mute_toggle(self) -> bool:
        return self.keyboard.press_key("volumemute")

    def play_pause(self) -> bool:
        return self.keyboard.press_key("playpause")

    def next_track(self) -> bool:
        return self.keyboard.press_key("nexttrack")

    def previous_track(self) -> bool:
        return self.keyboard.press_key("prevtrack")

    def set_brightness(self, percent: int) -> bool:
        if not 0 <= percent <= 100:
            raise ValueError("brightness percent must be 0..100")
        try:
            import screen_brightness_control as sbc  # type: ignore
        except ImportError as exc:
            raise UnsupportedCapability(
                "Brightness control needs the optional package: "
                "pip install screen-brightness-control (and supported hardware)."
            ) from exc
        try:
            sbc.set_brightness(percent)
            return True
        except Exception as exc:  # noqa: BLE001
            raise UnsupportedCapability(f"Brightness unsupported on this display: {exc}") from exc

    def get_brightness(self) -> int:
        try:
            import screen_brightness_control as sbc  # type: ignore
        except ImportError as exc:
            raise UnsupportedCapability(
                "Brightness control needs: pip install screen-brightness-control"
            ) from exc
        values = sbc.get_brightness()
        return int(values[0] if isinstance(values, list) else values)
