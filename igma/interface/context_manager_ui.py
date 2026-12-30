"""Context Manager page: mode switching and profile overview."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

MODE_DESCRIPTIONS = {
    "desktop": "Cursor, click/drag, scroll, app switching, show desktop.",
    "presentation": "Swipe for slides, pinch to click, hold palm to exit.",
    "drawing": "Index finger draws; two fingers cycle tool/colour.",
    "media": "Swipe to seek, volume, play/pause, track control.",
}


class ContextManagerWidget(QWidget):
    def __init__(self, app, parent=None) -> None:
        super().__init__(parent)
        self.app = app
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Interaction mode (also F5/F6/F7/F10)"))
        grid = QGridLayout()
        self.mode_buttons: dict[str, QPushButton] = {}
        for i, (mode, description) in enumerate(MODE_DESCRIPTIONS.items()):
            button = QPushButton(f"{mode.title()}\n{description}")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, m=mode: self._switch(m))
            self.mode_buttons[mode] = button
            grid.addWidget(button, i // 2, i % 2)
        layout.addLayout(grid)
        layout.addWidget(QLabel("Profiles (built-in modes + your custom profiles)"))
        self.profile_list = QListWidget()
        layout.addWidget(self.profile_list)
        self.refresh()

    def _switch(self, mode: str) -> None:
        self.app.switch_mode(mode)
        self.refresh()

    def refresh(self) -> None:
        for mode, button in self.mode_buttons.items():
            button.setChecked(self.app.mode == mode)
        self.profile_list.clear()
        for name in self.app.profiles.list_profiles():
            profile = self.app.profiles.get(name)
            marker = "● " if name == self.app.mode else "  "
            self.profile_list.addItem(f"{marker}{name} — {len(profile.mappings)} mappings")
