# IGMA V3 — Iron Gesture Mouse Agent

**Universal Gesture Interaction Platform.** Control your computer with natural
hand movements: move the cursor, click, scroll, switch apps, run
presentations, draw in the air, control media and windows — touchlessly.

> **Honest status (read this first).** IGMA V3 was built from scratch: the
> audit found the `gesture-mouse` repository empty and no prior IGMA code
> anywhere, so there was nothing to migrate (see [docs/AUDIT.md](docs/AUDIT.md)).
> All core logic — classification, context engine, dispatch, profiles,
> drawing, analytics, settings — is unit-tested (60 tests, stdlib only).
> The camera/MediaPipe loop, PySide6 GUI, OS input, global hotkeys, window
> control, brightness, and the PyInstaller build are implemented but were
> **not run on Windows hardware in the build environment**; verify them on
> your machine with the checklist under [Troubleshooting](#troubleshooting).
> Screenshots will be added after that first real run — none are faked here.

## Features

- **Context Engine** — the same gesture does different things per mode
  (desktop / presentation / drawing / media + your own profiles),
  deterministically, with hold-to-confirm gesture switching so modes never
  flip accidentally. [docs/CONTEXT_ENGINE.md](docs/CONTEXT_ENGINE.md)
- **Gesture shortcuts** — configurable gesture→keyboard mappings with hold
  durations, cooldowns, and conflict detection.
- **System controls** — volume, mute, play/pause, next/previous track;
  brightness where hardware + optional package support it, with clear
  errors otherwise.
- **Custom Gesture Studio** — edit mappings, create/import/export profiles
  (strictly validated; arbitrary code is impossible by construction), live
  recognition feedback. [docs/GESTURE_STUDIO.md](docs/GESTURE_STUDIO.md)
- **Air drawing** — index-finger drawing with colours, brush sizes, eraser,
  undo/redo, clear, PNG export (PPM fallback without Pillow).
- **Spatial window control** — explicitly armed move/resize/maximize/
  restore/snap via isolated platform adapters.
- **Gesture analytics** — recognised/rejected counts, confidence, latency,
  camera FPS, CPU/memory, mode-switch frequency. Local SQLite only; camera
  footage is never stored or uploaded.
- **Dashboard + floating overlay** — nine-section PySide6 dashboard and a
  compact always-on-top overlay (mode, gesture, confidence, emergency stop).
- **Emergency stop** — F8 instantly disables gesture actions and releases
  any drag; F9 reactivates. The overlay button does the same.

## Gesture reference (defaults)

| Gesture | Desktop | Presentation | Drawing | Media |
|---|---|---|---|---|
| Index point | Move cursor | Move cursor | Draw | — |
| Pinch | Click (hold+move = drag) | Click | Pen up/down | — |
| Two finger | Scroll (move hand) | — | Cycle tool/colour | Previous track |
| Three-finger swipe ←/→ | Alt+Shift+Tab / Alt+Tab | — | — | — |
| Four finger (hold) | Show desktop (Win+D) | — | — | — |
| Fist (hold) | Right click | — | Clear canvas (1 s hold) | Mute toggle |
| Open palm (hold) | Pause/resume | Exit to desktop | Exit to desktop | Play/pause |
| Thumbs up | — | Start slideshow (F5) | — | Next track |
| Swipe → / ← | Alt+Tab / Alt+Shift+Tab | Next / previous slide | Redo / undo | Seek forward / back |
| Swipe ↑ / ↓ | — | — / blank screen (B) | — | Volume up / down |

Mode hotkeys: **F5** desktop · **F6** presentation · **F7** drawing ·
**F10** media · **F8** emergency stop · **F9** reactivate.
Every mapping is editable in the Gesture Studio.

## Architecture

```
igma/
├── core/          camera, MediaPipe tracker, pure classifier + swipe,
│                  Context Engine, dispatcher (holds/cooldowns/e-stop), events
├── interactions/  mouse (smoothing/dead zone/pinch-drag), scroll, keyboard
│                  (validated shortcuts), media, window, drawing
├── studio/        profiles, validator (restricted actions), calibration
├── analytics/     statistics, performance monitor, SQLite storage
├── interface/     PySide6 dashboard, overlay, Gesture Studio, Context
│                  Manager, Settings, theme
├── platform/      Windows adapter, capability detection
├── config/        defaults.json, settings manager
└── app.py         orchestrator: camera thread → tracker → classifier →
                   context → dispatcher → controllers
main.py            entry point + headless CLI checks
tests/             60 stdlib unit tests with synthetic landmark fixtures
```

Design rules: core logic is pure Python with **lazy imports** for cv2,
MediaPipe, PyAutoGUI, pynput, PySide6 and friends — importing any `igma`
module works without them, which is what makes the test suite dependency-free.
Vision runs on its own thread; the UI only receives events. Analytics are
fed exclusively by real recognition events.

## Tech stack

Python 3.10-3.12 (MediaPipe has no 3.13+ wheels) · OpenCV · MediaPipe Hands · PyAutoGUI · PySide6 · NumPy ·
Pillow · pynput · SQLite (stdlib). Optional: pygetwindow (window control),
screen-brightness-control, psutil (CPU/memory), pycaw.

## Installation

```powershell
git clone <this-repo> igma
cd igma
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
# optional extras:
pip install pygetwindow screen-brightness-control psutil
```

## Camera setup

- Any webcam works; 720p+ and decent light improve landmark stability.
- Grant camera permission when Windows asks (Settings → Privacy → Camera →
  allow desktop apps). IGMA shows camera status in the dashboard and
  overlay whenever it is active.
- Check what your machine supports before launching:

```powershell
python main.py --capabilities
python main.py --list-cameras
python main.py --headless-check
```

## Running

```powershell
python main.py
```

Click **Start camera** on the Overview page. First run: open **Calibration**,
collect reach samples by tracing your comfortable hand area, and apply —
this sets the active region, dead zone, and sensitivity. Settings and
profiles persist under `~/.igma/`.

## Configuration

`igma/config/defaults.json` ships the defaults; your overrides live in
`~/.igma/settings.json` (camera, confidence, pinch threshold, cursor
sensitivity/smoothing/dead zone/active region, scroll gain, overlay
opacity/position, hotkeys, analytics on/off, start mode). Values are
validated and clamped; corrupt files fall back to defaults with a log entry.
Gesture mappings live in profiles — edit them in the Gesture Studio or
import/export JSON bundles.

## Development

```powershell
python -m unittest discover -s tests -v   # stdlib only, no camera needed
python -m compileall igma main.py
```

Tests use synthetic 21-landmark fixtures (`tests/fixtures.py`) and fake OS
backends, covering classification, swipes, context switching, dispatcher
holds/cooldowns, emergency stop + drag release, cursor maths, pinch
click/drag, shortcut validation (including rejection of shell-like input),
profile import atomicity, config round-trips, calibration, drawing
undo/redo/export, and analytics/SQLite.

## Packaging (Windows)

```powershell
pip install pyinstaller
pyinstaller packaging/igma.spec
```

Produces `dist/IGMA/IGMA.exe` (onedir — reliability over size, MediaPipe
data files included). Drop an `assets/igma.ico` in before building to brand
the executable. First-run guidance: camera permission prompt, then the
Calibration page.

## Privacy & security

- All camera processing is local. Frames are never stored or uploaded;
  analytics store only gesture names, acceptance, confidence, mode, and
  timestamps in a local SQLite file (disable in Settings).
- Imported profiles are validated against a restricted action system —
  no arbitrary code, commands, or paths can be expressed.
- Window control must be explicitly armed; brightness/window features fail
  with clear messages when unsupported.
- PyAutoGUI's failsafe stays enabled (slam the cursor into a corner to
  abort), and F8 is always available as the emergency stop.

## Troubleshooting

- **Dashboard won't launch** — run `python main.py --capabilities`; install
  missing packages from `requirements.txt`.
- **Camera won't open** — another app may hold it; check Windows camera
  privacy settings; try a different `--list-cameras` index in Settings.
- **Cursor jittery / can't reach edges** — run Calibration; raise smoothing
  or dead zone in Settings; improve lighting.
- **Clicks fire accidentally** — raise *Min. gesture confidence* or the
  pinch threshold in settings.
- **F8/F9 do nothing** — pynput may be missing or blocked; the overlay
  emergency button always works. Check the log output with `--verbose`.
- **Window control errors** — needs `pygetwindow` on Windows and the
  explicit Arm toggle on the Spatial Window Control page.
- **First real-hardware checklist** — camera opens, landmarks track, cursor
  moves smoothly, pinch click + drag, scroll, F8/F9, mode hotkeys, drawing
  export, overlay drag/opacity, one profile export→import round-trip.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 MUSA.
