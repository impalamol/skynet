# Realistic human Avatar update

The default face renderer now uses `Face.style = "realistic"` and the existing `Face` animation state. It retains the existing state, gaze, blink, mouth, expression-muscle and speaking fields and adds a photo-based renderer with independently drawn animated eye/mouth layers, a subtle luminous identity chip, and a code-rendered cyan HUD stage.

This is a 2D portrait-based animated avatar, not a fully rigged 3D human or AI-generated live video. It can animate the supported overlays from the existing state values; natural phoneme-accurate lip-sync and fully realistic eyelid deformation are not guaranteed. The original robot/vector/cartoon face code is preserved unchanged in `backups/old_face_before_realistic_avatar/`.

## Switch back

In `face.py`, set `Face.style = "classic"` to use the original procedural robot mask, or `"avatar"` / `"cartoon"` for the existing alternative renderers. Original copies are also in the backup directory.

## Routing regression fix

The `predict` / `forecast` market command now accepts known assets and explicit ticker formats rather than treating every two-word phrase as a market symbol. This prevents a general request such as `predict future technologies` from starting a market-data request for an invalid ticker. Generic action errors are no longer mislabeled as browser faults.
