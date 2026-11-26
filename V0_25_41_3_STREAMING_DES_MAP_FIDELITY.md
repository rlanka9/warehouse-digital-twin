# v0.25.41.3 — Streaming DES + Map Fidelity

- Replaced full-shift DES precomputation with an interactive Python DES session and rolling look-ahead event buffer.
- Browser replays immutable timestamped DES events; it does not poll or interpolate server X/Y snapshots.
- Run becomes available immediately after DES initialization; future DES events are generated in the background.
- Visual clock never advances beyond the authoritative event buffer.
- Restored Layout Designer background behavior with `preserveAspectRatio="none"`, matching the designer's 1000×650 coordinate system so the floor-plan image and authored travel network remain aligned.
