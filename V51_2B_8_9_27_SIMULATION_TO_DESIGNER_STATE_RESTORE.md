# v51.2B.8.9.27 — Simulation → Designer Applied-State Restore

## Problem
Opening WMS network diagnostics from Simulation navigated to Designer with only a diagnostic flag. Designer then loaded a browser draft/default project instead of the exact warehouse snapshot currently applied to Simulation.

## Fix
- Added `GET /api/designer/runtime/project` to rehydrate the applied runtime snapshot as a native `warehouse-simulation-project-v1`.
- Simulation `Open in Designer` now opens `/designer?applied_runtime=1&wmsdiag=1`.
- Designer loads the applied runtime project before Spatial handoff or localStorage fallback.
- WMS diagnostics are overlaid only after the applied warehouse is restored.
- Restored project includes layout, racks, travel paths, operational zones, constraints, travel graph, demand, supply, scenarios, process configuration, background/layout state, and applied timestamp.
- Updated visible build labels to v51.2B.8.9.27.

## Validation
- Applied runtime rehydration regression added.
- Simulation navigation regression added.
- Designer boot-priority regression added.
- Full suite: 299/299 passing.
