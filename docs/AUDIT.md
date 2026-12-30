# IGMA V3 — Stage 1 Audit

Date: 2026-12-30

## Finding

The audit target did not exist. Verified before any code was written:

- The GitHub repository `PrisamBistaaaTHEGREATTT/gesture-mouse` is **empty**:
  0 files, 0 commits (GitHub API returns "Git Repository is empty"), created
  2026-11-16 with only the description "This is a simple app that allows you
  to control the mouse using hand gestures".
- No IGMA / gesture-mouse code exists anywhere in the local workspace.

There was therefore no V1/V2 codebase to preserve, migrate, or conflict with.
IGMA V3 is built from scratch in this repository, implementing the full V3
brief **including** the brief's "existing functionality to preserve" list as
baseline features (webcam hand tracking, landmarks, cursor movement +
smoothing + sensitivity + dead zone, confidence gating, scrolling, click
gestures, calibration, camera management, config persistence, F8/F9
emergency control, logging). This document exists so nobody later mistakes
V3 for an evolution of code that was never there.

## Feature status at V3.0.0

Implemented and unit-tested (pure logic, synthetic landmarks): gesture
classifier + swipe detection, Context Engine, dispatcher (cooldowns, holds,
e-stop gate), cursor mapping/smoothing/dead zone, pinch click/drag state
machine, scroll, validated shortcut system, media keys, window snap
geometry + arming gate, air-drawing model + undo/redo + export, profile
CRUD/import/export with strict validation, calibration maths, analytics
statistics + SQLite storage, settings persistence, capability detection,
full pipeline (`IgmaApp.process_landmarks`).

Implemented but only compile-checked in the build environment (no camera,
no Windows, no PySide6 there): MediaPipe tracking loop, PySide6 dashboard
and overlay rendering, PyAutoGUI OS input, pynput global hotkeys,
pygetwindow window manipulation, brightness control, PyInstaller packaging.
These must be verified on the target Windows machine — see README
"Honest status".
