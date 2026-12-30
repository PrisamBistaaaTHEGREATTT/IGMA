"""Shared dark theme: charcoal, electric blue, violet. No fake gloss."""

CHARCOAL = "#14161c"
PANEL = "#1c1f27"
BORDER = "#2b2f3a"
TEXT = "#e8eaf2"
MUTED = "#9aa1b5"
BLUE = "#4da3ff"
VIOLET = "#9a6bff"
GREEN = "#3ddc97"
RED = "#ff5c6c"

STYLESHEET = f"""
QMainWindow, QWidget {{ background: {CHARCOAL}; color: {TEXT};
    font-family: "Segoe UI", "Inter", sans-serif; font-size: 13px; }}
QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#title {{ font-size: 20px; font-weight: 600; }}
QLabel#heading {{ font-size: 15px; font-weight: 600; }}
QPushButton {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 7px 14px; }}
QPushButton:hover {{ border-color: {BLUE}; }}
QPushButton:checked {{ background: {BLUE}; color: #0b0e14; font-weight: 600; }}
QPushButton#danger {{ border-color: {RED}; color: {RED}; font-weight: 600; }}
QPushButton#primary {{ background: {BLUE}; color: #0b0e14; font-weight: 600; }}
QListWidget, QTableWidget, QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px; }}
QListWidget::item:selected {{ background: {BLUE}; color: #0b0e14; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0;
    border-radius: 7px; background: {BLUE}; }}
QProgressBar {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 6px;
    height: 10px; text-align: center; }}
QProgressBar::chunk {{ background: {VIOLET}; border-radius: 5px; }}
"""
