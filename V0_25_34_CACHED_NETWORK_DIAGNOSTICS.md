# v0.25.34 — Cached Network Diagnostics

Performance release for large warehouse layouts.

- Computes network diagnostics once when diagnostics are enabled.
- Reuses cached component, issue, rack-reachability, Pack, and controlled-aisle results during render and Next Issue navigation.
- Invalidates the cache whenever the layout is edited.
- Removes repeated simulation-readiness scans from per-object rendering of Pack/Drop and traffic-control objects.
- `Next Network Issue` now only selects/zooms to the cached issue instead of rebuilding the network.
- Network validation remains authoritative; this change does not relax routing or connectivity rules.
