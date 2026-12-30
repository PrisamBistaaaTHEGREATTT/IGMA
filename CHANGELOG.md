# Changelog

## [Unreleased]

### Fixed
- Camera startup: Start changed the button but the camera never activated.
  Root cause chain: unbounded `mediapipe>=0.10` installs MediaPipe 1.x,
  which removed the legacy `mp.solutions` API; the resulting AttributeError
  killed the vision thread silently because only CameraError/TrackerError
  were caught, and the dashboard had already set "Stop camera"
  optimistically. Now: mediapipe pinned to 0.10.21 (numpy<2), tracker fails
  loudly with the fix, every startup exception surfaces, a real
  STOPPED/STARTING/RUNNING/ERROR state machine drives the button (RUNNING
  only after the first captured frame), Windows tries CAP_DSHOW first,
  occupied/no-frame cameras produce a clear diagnostic, staged timestamped
  startup logging, and a live camera preview on the Overview page.
  Requires Python 3.10-3.12 (MediaPipe has no 3.13+ wheels).

## [3.0.0] - 2026-12-30

Initial release of IGMA V3 — Universal Gesture Interaction Platform.
Audit note: no prior IGMA codebase existed (the gesture-mouse GitHub repo
was empty); V3 is built from scratch. See `docs/AUDIT.md`.

### Added
- Core engine: pure-Python gesture classifier (open palm, fist, index
  point, pinch, two/three/four finger, thumbs up) with confidence, plus
  stateful swipe detection; deterministic Context Engine (desktop /
  presentation / drawing / media + custom profiles) with hold-to-confirm
  gesture switching; dispatcher with confidence gate, hold durations,
  cooldowns, and an emergency-stop gate (F8 off / F9 on).
- Interactions: cursor mapping with EMA smoothing, dead zone, sensitivity
  and active-region calibration; pinch click/drag state machine; two-finger
  scroll; validated keyboard-shortcut system (restricted actions, no
  arbitrary code); media/volume controls; guarded brightness; armed spatial
  window control (move/resize/maximize/restore/snap); air drawing with
  tools, colours, eraser, undo/redo, clear, PNG/PPM export.
- Custom Gesture Studio: profile CRUD, mapping editor, conflict detection,
  validated JSON import/export, restore defaults, live test feedback.
- Analytics: recognised/rejected counts, confidence, pipeline latency,
  camera FPS, CPU/memory, context-switch frequency; local SQLite storage.
  No video is stored or uploaded.
- PySide6 dashboard (Overview, Gesture Studio, Context Manager, System
  Controls, Air Drawing, Spatial Window Control, Analytics, Calibration,
  Settings) and a compact always-on-top draggable overlay with emergency
  stop. Dark charcoal theme, electric-blue/violet accents.
- Settings persistence (atomic JSON, defaults merge, validation), global
  hotkeys (F5–F10), capability detection, headless CLI checks, PyInstaller
  spec, 60 unit tests (stdlib only).
