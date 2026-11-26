# v0.25.41.5 — Continuous Route Playback

- Keeps Python DES and EDGE_ENTER / EDGE_EXIT events authoritative.
- Treats consecutive graph edges as one continuous visual travel trajectory; the SVG marker is not restarted at graph-node boundaries.
- Forklift marker positions are updated on requestAnimationFrame.
- Dashboard, resource cards, metrics, and event DOM updates are throttled to 4 Hz so heavy DOM work cannot stall 60 FPS forklift animation.
- Normal Event Stream hides EDGE_ENTER / EDGE_EXIT and node-level technical events.
- PADC map/layout/network data are unchanged.
