# Silver Flight Gestures — experimental ZeroG module

| Gesture | Action |
|---|---|
| Down | Temporarily request 1% comma display brightness |
| Up | Restore native saved/automatic brightness |
| Left | Quiet Mode after a 0.65-second double-swipe window |
| Left twice | Request a native drive bookmark; Quiet Mode stays unchanged |
| Right | Restore cooperating optional sound packs |

Start in the central empty road-camera area. Vertical gestures cover 12% of screen height; horizontal gestures cover 8% of width. Use a clear movement lasting 0.04–1.5 seconds. Start within the middle 60% of width and between 18% and 78% of screen height; native controls still own their touches. Horizontal gestures initially support the large UI on comma 3X. Compact UI retains its native left-swipe bookmark. On the large UI, start the second left swipe within 0.65 seconds after releasing the first. Each stroke uses the normal duration limit. Bookmarks use the native availability and authority checks; the receipt says Bookmark requested, not upload confirmed.

**Built locally, not installed or tested on hardware.** Public source: https://github.com/azgone3d/ZeroG. Add `azgone3d/ZeroG` as a source in Galaxy to review the experimental package. There are no game sounds, credentials, recordings or vehicle modifications in the payload.

## Version 0.4.1

Enlarges the silent gesture confirmations from 28 to 56 pixels on the large UI, and from 11 to 18 pixels on compact UI, with larger padding. Long messages still shrink to fit the available width. Placement, 1.8-second duration, gesture actions and alert-priority checks are unchanged. No sound is added. Refresh the Galaxy source and update to **0.4.1**, then restart while parked. Hardware readability testing remains pending.

## Version 0.4.0

Adds double-left bookmarking on the large UI and lowers temporary dimming from 5% to 1%. A single left swipe waits 0.65 seconds before Quiet Mode; starting another left swipe within that window lets it finish within the normal 1.5-second stroke limit. A recognized double-left requests one bookmark through the native guarded favorite action and does not change Quiet Mode. Unavailable or rejected bookmarks report `Bookmark unavailable`. A new toggle can disable double-left and restore immediate single-left Quiet Mode. Double-left can remain enabled when Quiet Mode is disabled.

A new session-render hook checks the single-left timer without sleeping or starting a thread. Another direction, invalid second stroke, cancellation, native-owned touch, warning, stale status, reverse, projection, sleep, page or drive change cancels the pending action. Compact UI keeps its native gesture. Swipe-up and native warning brightness restoration remain available. All 67 local tests pass; device gesture testing is pending.

Update this module to **0.4.0** in Galaxy, review the added session-render hook and actions access, then restart while parked. Test a single left and a double left separately on the stationary driving screen. Check the route bookmark afterward. Disable the module and restart to roll back.
## Version 0.3.3

Makes thumb swipes easier after the user confirmed all four actions worked but recognition was difficult. Horizontal travel drops from 18% to 8% of width; vertical travel from 20% to 12% of height. Direction dominance relaxes from 2.5:1 to 1.4:1. The start zone expands from 35-65% to 20-80% of width and from 25-65% to 18-78% of height. Early diagonal jitter is allowed to settle before direction locks; ambiguous final diagonals remain rejected. Time allowance becomes 0.04-1.5 seconds. Native ownership, freshness, alert, reverse and projection guards remain in place. All 47 local tests pass; the new sensitivity still needs user testing on hardware.

## Version 0.3.2

Adds 1.8-second visual receipts for each accepted swipe and a once-per-drive `Gestures v0.3.2 ready` badge when the driving screen is visible, the car is stopped and status is fresh/alert-free. No new audio is played. Warnings, prompts, reverse, projection, stale status and screen sleep suppress feedback. Native rendering always runs first and exactly once. The optional test overlay is shown only with a known speed of 0-0.1 m/s; its outline and rejection hints are cosmetic.

### Test it while parked

1. In Galaxy, refresh the `azgone3d/ZeroG` source, update Silver Flight Gestures to **0.3.3**, review the added road-render hook, then restart when prompted.
2. Use the **driving/camera screen** with the vehicle stationary. These gestures do not operate on the offroad Home screen. Wait for fresh status and no warnings. Look for the version badge once at startup (now v0.3.3).
3. In the module settings, enable **Show swipe test hints when stopped** and restart to apply. A rectangle outlines the central starting area. Begin inside it; swipe vertically at least 12% of screen height or horizontally at least 8% of width, within 0.04-1.5 seconds.
4. Look for `Swipe down: dim requested`, `Swipe up: brightness restored`, `Swipe left: quiet requested`, or `Swipe right: theme audio restored`. A receipt confirms gesture acceptance, not a physical brightness measurement or that legacy audio packs were muted.
5. If the badge/outline never appears, check the installed version, enabled module/switches and restart status before evaluating the gesture. If a receipt appears but the requested change does not, report that separately. Turn test hints off after testing.

Local tests pass; this release has not established the cause of the reported device failure and has not been installed by this agent. Compact coordinate width now matches the native 536-pixel layout.

## Version 0.3.1

Fixed the large-screen Uniden ownership check. An existing widget no longer blocks every gesture; only its `claimed` touch state blocks them. Reviewed against StarPilot `e0cc91abe95020b919fc544404de68d9bc7f31b3` and testing `b18ad631a32f832835ba29b328a16ab0f052c9a6`. The e0cc91a commit itself changes Toyota LKAS buttons; it is the source reference, not an upstream gesture fix. All 29 local tests pass, including unclaimed widgets, claimed presses/moves and checking ownership before native release clears it. Device validation remains pending.

## What Quiet Mode actually covers

This exports `optional_audio_allowed()` and `dispatch_optional(callback, ...)` for cooperating cosmetic sound packs. Existing ZeroG automatic `sounds` mappings do **not** consult this gate. It is not a global mute and does not stop an already-playing clip. Use it for our future theme voices/chimes, never for native safety alerts. No master mixer, native alert player or ZeroG dispatcher is modified.

The UI shares a 28-byte record in RAM with a two-second heartbeat lease. Readers check its checksum, time and drive identity. If the UI exits or the channel is unavailable/corrupt, optional audio becomes allowed again. Quiet Mode resets between drives/reboots. After the first user gesture opens the channel, heartbeat updates only touch mapped RAM; they do not write settings or perform disk I/O each frame.

Packs using this feature must import the exported library through ZeroG's supported `extension.imports` with the actual published source and exact `0.4.0` version. Call `context.libraries.<alias>.dispatch_optional(your_optional_player, ...)` from their service, or `libraries.<alias>.dispatch_optional(...)` from their hook. Their player must retain its own alert-priority and freshness checks. Do not also configure the same clips under automatic `sounds`, which would play them separately. Galaxy source: `azgone3d/ZeroG`.

## Brightness and input boundaries

Only the comma screen is affected. Factory cluster illumination and the head unit are unchanged. No saved brightness preference is overwritten. Any warning/prompt, stale driving-status data, screen sleep or drive change clears dimming and restores native presentation. Native touch handlers are called once. Settings, reverse, projection, navigation-owned touches, Quick Select, SLC prompts and controls are excluded. Two independent module toggles appear in Galaxy; settings apply when hooks restart.

## Build and review

Run `python catalog.py` here to refresh payload hashes and `zerog.json`. Run `python -m unittest discover -s tests -v` for local checks. This small builder is specific to this extension; it does not replace ZeroG's device compatibility, consent or staging checks.

The repository layout is ready for a ZeroG source or a Studio development upload: `modules/silver-flight-gestures/module.json` and `files/extension/`. Review/upload through the normal ZeroG workflow while parked. The next required checks are compatibility against the installed release, touch ownership, real brightness restoration, warning visibility, a cooperating audio pack, and disable/restart recovery. Local tests do not establish road behavior. Disable the module and restart to remove its hooks. It uses private native UI fields, so future updates can require revision.

