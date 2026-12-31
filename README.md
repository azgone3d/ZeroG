# Silver Flight Gestures — experimental ZeroG module

| Gesture | Action |
|---|---|
| Down | Temporarily request 5% comma display brightness |
| Up | Restore native saved/automatic brightness |
| Left | Quiet Mode for cooperating optional sound packs |
| Right | Restore cooperating optional sound packs |

Start in the central empty road-camera area. Vertical gestures cover 20% of screen height; horizontal gestures cover 18% of width. Use one deliberate movement lasting 0.08–1 second. Horizontal gestures initially support the large UI on comma 3X. Compact UI retains its native left-swipe bookmark. No new bookmark action is installed.

**Built locally, not installed or tested on hardware.** Public source: https://github.com/azgone3d/ZeroG. Add `azgone3d/ZeroG` as a source in Galaxy to review the experimental package. There are no game sounds, credentials, recordings or vehicle modifications in the payload.

## What Quiet Mode actually covers

This exports `optional_audio_allowed()` and `dispatch_optional(callback, ...)` for cooperating cosmetic sound packs. Existing ZeroG automatic `sounds` mappings do **not** consult this gate. It is not a global mute and does not stop an already-playing clip. Use it for our future theme voices/chimes, never for native safety alerts. No master mixer, native alert player or ZeroG dispatcher is modified.

The UI shares a 28-byte record in RAM with a two-second heartbeat lease. Readers check its checksum, time and drive identity. If the UI exits or the channel is unavailable/corrupt, optional audio becomes allowed again. Quiet Mode resets between drives/reboots. After the first user gesture opens the channel, heartbeat updates only touch mapped RAM; they do not write settings or perform disk I/O each frame.

Packs using this feature must import the exported library through ZeroG's supported `extension.imports` with the actual published source and exact `0.3.0` version. Call `context.libraries.<alias>.dispatch_optional(your_optional_player, ...)` from their service, or `libraries.<alias>.dispatch_optional(...)` from their hook. Their player must retain its own alert-priority and freshness checks. Do not also configure the same clips under automatic `sounds`, which would play them separately. There is intentionally no fabricated source URL in this draft.

## Brightness and input boundaries

Only the comma screen is affected. Factory cluster illumination and the head unit are unchanged. No saved brightness preference is overwritten. Any warning/prompt, stale driving-status data, screen sleep or drive change clears dimming and restores native presentation. Native touch handlers are called once. Settings, reverse, projection, navigation-owned touches, Quick Select, SLC prompts and controls are excluded. Two independent module toggles appear in Galaxy; settings apply when hooks restart.

## Build and review

Run `python catalog.py` here to refresh payload hashes and `zerog.json`. Run `python -m unittest discover -s tests -v` for local checks. This small builder is specific to this extension; it does not replace ZeroG's device compatibility, consent or staging checks.

The repository layout is ready for a ZeroG source or a Studio development upload: `modules/silver-flight-gestures/module.json` and `files/extension/`. Review/upload through the normal ZeroG workflow while parked. The next required checks are compatibility against the installed release, touch ownership, real brightness restoration, warning visibility, a cooperating audio pack, and disable/restart recovery. Local tests do not establish road behavior. Disable the module and restart to remove its hooks. It uses private native UI fields, so future updates can require revision.
