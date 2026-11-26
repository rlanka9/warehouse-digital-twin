# v51.2B.8.9.24 — Historical WMS Release Mode

## Fix
Simulation-ready reconciled WMS workloads compile with `release.mode = historical`.
The runtime release policy now supports that mode and preserves each imported order's historical `release_time` / `release_min` exactly.

## Behavior
- Generated continuous/waveless demand: unchanged.
- Generated wave demand: unchanged.
- Imported reconciled WMS workload: released according to imported historical timing.
- Historical mode does not create synthetic release times or wave buckets.

## Regression
Added a focused regression verifying historical release preserves the imported release time and does not assign a wave id.
Full suite: 292/292 passing.
