#!/usr/bin/env python3
"""IGMA V3 entry point.

  python main.py                  launch the dashboard (needs PySide6 + camera deps)
  python main.py --capabilities   report what this machine can do
  python main.py --list-cameras   list usable camera indices
  python main.py --headless-check verify core logic without GUI/camera
"""

from __future__ import annotations

import argparse
import logging
import sys


def headless_check() -> int:
    """Exercise classifier/context/dispatcher with synthetic landmarks."""
    from igma.app import IgmaApp
    from igma.config.settings_manager import SettingsManager
    from igma.core.gesture_classifier import Gesture, classify
    from tests.fixtures import make_hand
    import tempfile
    from pathlib import Path

    result = classify(make_hand(index=True))
    assert result.gesture is Gesture.INDEX_POINT, result
    from igma.interactions.mouse_controller import MouseController

    class _NullBackend:
        def move_to(self, x, y): pass
        def click(self, button="left"): pass
        def mouse_down(self, button="left"): pass
        def mouse_up(self, button="left"): pass
        def scroll(self, amount): pass
        def screen_size(self): return (1920, 1080)

    with tempfile.TemporaryDirectory() as tmp:
        app = IgmaApp(SettingsManager(Path(tmp) / "settings.json"),
                      mouse=MouseController(backend=_NullBackend()))
        action = app.process_landmarks(make_hand(index=True), timestamp=1.0)
        assert action == "mouse:move", action
        app.emergency_stop()
        assert app.process_landmarks(make_hand(index=True), timestamp=2.0) is None
        app.reactivate()
    print("IGMA headless check: OK (classifier, context, dispatcher, e-stop)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="igma", description=__doc__)
    parser.add_argument("--list-cameras", action="store_true")
    parser.add_argument("--capabilities", action="store_true")
    parser.add_argument("--headless-check", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.capabilities:
        from igma.platform.system_capabilities import format_report

        print(format_report())
        return 0
    if args.list_cameras:
        from igma.core.camera_manager import list_cameras

        cameras = list_cameras()
        print("Cameras:", cameras if cameras else "none found (or OpenCV not installed)")
        return 0
    if args.headless_check:
        return headless_check()

    from igma.app import IgmaApp
    from igma.interface.dashboard import launch

    try:
        return launch(IgmaApp())
    except RuntimeError as exc:
        print(f"Cannot launch dashboard: {exc}", file=sys.stderr)
        print("Try: python main.py --capabilities", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
