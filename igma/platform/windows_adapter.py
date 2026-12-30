"""Windows-specific actions, isolated behind capability checks."""

from __future__ import annotations

import platform

from igma.interactions.keyboard_controller import KeyboardController


class WindowsAdapter:
    def __init__(self, keyboard: KeyboardController | None = None) -> None:
        self.keyboard = keyboard or KeyboardController()
        self.is_windows = platform.system() == "Windows"

    def show_desktop(self) -> bool:
        """Win+D on Windows; a clear no-op error elsewhere."""
        if not self.is_windows:
            raise RuntimeError(
                "Show-desktop (Win+D) is Windows-only; this session is "
                f"{platform.system()}."
            )
        return self.keyboard.execute("win+d")

    def task_view(self) -> bool:
        if not self.is_windows:
            raise RuntimeError("Task View (Win+Tab) is Windows-only.")
        return self.keyboard.execute("win+tab")
