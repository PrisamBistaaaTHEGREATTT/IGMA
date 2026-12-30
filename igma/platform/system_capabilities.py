"""Capability detection: what this machine/session can actually do."""

from __future__ import annotations

import importlib.util
import platform
import sys


def _installed(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def capability_report() -> dict:
    system = platform.system()
    return {
        "os": system,
        "os_release": platform.release(),
        "python": sys.version.split()[0],
        "is_windows": system == "Windows",
        "packages": {
            "opencv (cv2)": _installed("cv2"),
            "mediapipe": _installed("mediapipe"),
            "pyautogui": _installed("pyautogui"),
            "PySide6": _installed("PySide6"),
            "numpy": _installed("numpy"),
            "Pillow": _installed("PIL"),
            "pynput": _installed("pynput"),
            "pygetwindow": _installed("pygetwindow"),
            "screen-brightness-control": _installed("screen_brightness_control"),
            "psutil": _installed("psutil"),
            "pycaw": _installed("pycaw"),
        },
        "features": {
            "hand_tracking": _installed("cv2") and _installed("mediapipe"),
            "mouse_keyboard_control": _installed("pyautogui"),
            "desktop_gui": _installed("PySide6"),
            "global_hotkeys": _installed("pynput"),
            "window_control": _installed("pygetwindow") and system == "Windows",
            "brightness_control": _installed("screen_brightness_control"),
            "png_export": _installed("PIL"),
        },
    }


def format_report(report: dict | None = None) -> str:
    report = report or capability_report()
    lines = [
        f"OS: {report['os']} {report['os_release']}  Python: {report['python']}",
        "Packages:",
    ]
    lines += [f"  {'[x]' if ok else '[ ]'} {name}" for name, ok in report["packages"].items()]
    lines.append("Features:")
    lines += [f"  {'[x]' if ok else '[ ]'} {name}" for name, ok in report["features"].items()]
    return "\n".join(lines)
