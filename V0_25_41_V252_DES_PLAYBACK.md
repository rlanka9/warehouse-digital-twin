# v0.25.41 — V25.2 DES Playback Architecture

Root-cause correction for live forklift flicker.

## What changed
- Restores the proven V25.2 visualization pattern: Python DES runs authoritatively and returns a timestamped event timeline.
- Browser uses one `requestAnimationFrame` clock to replay that immutable DES timeline.
- Forklift position is calculated directly from `EDGE_ENTER.start_min/end_min` and graph-node geometry on every animation frame.
- Removes HTTP polling and snapshot-to-snapshot position interpolation from the visualization path.
- 1× means one simulated second per wall-clock second; speed changes re-anchor the frame clock.
- Pause freezes playback; Step advances to the next authoritative DES event.
- Current-task inspector is reconstructed from authoritative DES events at the current playback timestamp.

## Why
V25.2's Python-DES browser mode precomputed DES events and rendered actor position as a pure function of playback time. v0.25.40 introduced repeated `/api/live/advance` polling plus a second 140 ms interpolation layer. That added two independent time domains and caused visible position corrections/flicker.
