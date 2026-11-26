# v0.25.40 — Unified Live Simulation
- V25_2-style Run / Pause / Step / Reset controls on the actual applied warehouse layout.
- Python DES remains authoritative; browser only advances and renders live snapshots.
- Forklift positions and routes are rendered from DES worker state.
- Live task/event stream, resource status, simulation clock, queue, utilization, distance, traffic conflicts and blocked time.
- Uses the applied designer graph; no separate hard-coded PA2 simulation geometry.
