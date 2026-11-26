# v0.25.26 — Nearest Route Connection
Built from v0.25.25 recovery-safe branch.

- Renames the automatic action to **Connect to Nearest Route**.
- Target no longer needs to be marked Trunk.
- Searches enabled routes sharing the selected path's travel mode.
- Evaluates both source endpoints against route segments, not route endpoints.
- Prefers straight/orthogonal extension where available; otherwise uses the nearest point on a segment.
- Enforces a user-set maximum connection distance (default 100 ft).
- Inserts a real junction into the target route and extends the source path to it.
- Retains v0.25.25 project-integrity/autosave protection.
