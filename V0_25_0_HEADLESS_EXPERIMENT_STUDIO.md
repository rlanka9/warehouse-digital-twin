# v0.25.0 — Headless Experiment Studio

Adds a dedicated `/experiment-studio` workspace that runs scenario batches without animation using the same `PythonWarehouseSimulation` and PA2 routing/physics used by the live simulation.

## New capabilities
- Dedicated headless experiment UI
- Scenario matrix editing
- One-click supply sweep (6–10 bundles)
- One-click demand sweep (60–140 orders/hour)
- 1/4/8/12-hour fixed horizons
- 1–20 replications using deterministic seed series
- Aggregated mean/min/max/stdev metrics
- Per-replication detail
- Throughput comparison bars
- CSV export
- `/api/v025/experiments` batch endpoint

No browser animation participates in experiment execution.
