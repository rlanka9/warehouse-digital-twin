# v0.23.3 — Deterministic Reset

Reset now reconstructs the authoritative Python DES run at simulation time zero while preserving the current Demand, Resource, Run Config, horizon, seed, and playback configuration.

Reset clears:
- playback state and wall-clock interpolation anchor
- simulation replay clock
- manually injected tasks
- Python event/task/resource replay state before rebuild
- actor/routes SVG state
- legacy browser queue/counter state
- aisle occupancy and waiting queues
- throughput trend display

After rebuild, all enabled resources are rendered at the Pickers Zone and the Python event stream is positioned at 00:00:00.

Manual injections are intentionally run-scoped and are removed by Reset. Saved/configured demand and supply settings are not removed.
