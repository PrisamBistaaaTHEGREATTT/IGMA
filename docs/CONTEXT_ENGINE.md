# Context Engine

The Context Engine (`igma/core/gesture_context.py`) is IGMA's core idea:
**the same gesture means different things in different modes**, resolved
deterministically in microseconds. No LLM is involved in real-time gesture
interpretation.

## Modes

| Mode | Purpose | Example |
|---|---|---|
| `desktop` | Everyday cursor control | Two-finger = scroll |
| `presentation` | Slides | Swipe right = next slide |
| `drawing` | Air drawing | Two-finger = cycle tool/colour |
| `media` | Playback | Swipe right = seek forward |

Custom profiles (Gesture Studio) are additional contexts with their own
mappings; the engine treats built-in modes and user profiles uniformly.

## Resolution

`ContextEngine.resolve(gesture)` looks the gesture up in the active
profile's mapping table and returns an action string from the restricted
action system (e.g. `mouse:move`, `shortcut:alt+tab`, `media:play_pause`,
`context:desktop`). Unmapped gestures resolve to `None` and are counted as
rejected in analytics.

## Switching without accidents

- **Manual switches** (dashboard, overlay, F5/F6/F7/F10 hotkeys) are
  immediate.
- **Gesture switches** (`context:*` actions, e.g. holding an open palm in
  presentation/drawing mode to return to desktop) require the pose to be
  held for `switch_hold_seconds` (default 0.8 s) *and* the dispatcher's
  per-action hold duration. A passing pose cannot flip modes.
- Built-in modes cannot be deleted; deleting the active custom profile
  falls back to `desktop`.

## Holds, cooldowns, conflicts

The dispatcher (`igma/core/gesture_dispatcher.py`) enforces, per action:
minimum recognition confidence, hold-to-activate durations (e.g. fist =
right click needs 0.5 s, four-finger show-desktop 0.8 s, drawing clear
1.0 s), a cooldown after discrete actions, and once-per-hold firing.
Continuous actions (`mouse:move`, `mouse:scroll`, `draw:stroke`,
`mouse:click_drag`) fire every frame. `find_conflicts()` in the validator
warns when two poses drive the same continuous action.
