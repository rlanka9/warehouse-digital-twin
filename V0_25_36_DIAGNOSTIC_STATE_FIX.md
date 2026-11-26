# v0.25.36 — Diagnostic State Fix

- Fixes a runtime exception caused by missing `badControlIds` in cached diagnostic data.
- `Validate Connectivity` now computes and caches the issue list and immediately updates the diagnostic summary.
- `Next Issue` automatically enables diagnostics and opens the first issue; no separate Show Diagnostics step is required.
- Adds `Previous Issue` navigation.
- Inspector remains visible after validation and always reports issue count, object, reason, nearest compatible path, gap, and recommended action.
- Show/Hide Diagnostics now only controls canvas highlighting; it does not destroy the cached issue list.
