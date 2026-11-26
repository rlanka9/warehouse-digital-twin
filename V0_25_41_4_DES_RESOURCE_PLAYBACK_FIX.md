# v0.25.41.4 — DES Resource Playback Fix

- Fixed simulation graph coordinate mapping: designer travel graph stores node coordinates as `x_ft` / `y_ft`; playback now converts them back to canvas pixels using `canvas.feet_per_px`.
- Live start now returns zero-time DES initialization events and initializes the stream cursor after them, so task/route state is not lost.
- Forklift playback falls back to the first authoritative route node until the first edge interval is active instead of rendering no marker.
- Map fidelity/scaling behavior from v0.25.41.3 is preserved.
- Python DES remains authoritative; browser playback uses timestamped DES edge events.
