# Custom Gesture Studio

The Gesture Studio (dashboard section, `igma/interface/gesture_studio.py`,
logic in `igma/studio/`) configures gesture behaviour without code.

## What you can do

- **View and edit mappings** for any profile: every gesture gets an action
  from the restricted action list, or a custom shortcut typed as
  `shortcut:ctrl+shift+t`.
- **Create/delete custom profiles** (built-in modes are protected).
- **Import/export profiles** as JSON bundles. Import is all-or-nothing:
  every profile is validated before any is applied.
- **Restore defaults** for the four built-in modes.
- **Live test feedback**: the studio shows the currently recognised
  gesture, its confidence, and the action it resolves to in the active mode.
- **Conflict warnings** on save (e.g. two poses bound to `mouse:move`).

Sensitivity, dead zone, confidence threshold, and calibration live in the
Settings and Calibration sections; hold durations and cooldowns are part of
each profile (`hold_seconds`, `cooldown_seconds`) and travel with exports.

## Restricted action system (security)

Profiles are untrusted input. `igma/studio/gesture_validator.py` accepts
only:

- whitelisted simple actions (`mouse:*`, `media:*`, `draw:*`, `window:*`,
  `system:show_desktop`, `system:pause_toggle`),
- `shortcut:<keys>` where keys parse against a modifier/key whitelist,
- `context:<profile-name>` switches.

There is no way to express arbitrary code, shell commands, or file paths.
A profile containing `shell:rm -rf /` is rejected on import, and the test
suite proves it.

## Profile format

```json
{
  "igma_profile_bundle": 1,
  "profiles": [
    {
      "name": "gaming",
      "mappings": {"fist": "shortcut:space", "open_palm": "media:play_pause"},
      "hold_seconds": {"media:play_pause": 0.6},
      "cooldown_seconds": 0.35
    }
  ]
}
```
