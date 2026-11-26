# v0.24.0 — Unified Python DES Experiments

The Unified Studio experiment modal now calls `/api/v024/experiments` and runs every comparison through the same `PythonWarehouseSimulation` used by live simulation.

Experiment execution is fixed-horizon/headless: work remaining at the shift horizon stays as end backlog rather than being drained after the horizon.

Metrics: arrivals, completions, throughput/hour, end backlog, average cycle time, average resource utilization, average/max aisle wait, total travel distance, and top congested aisles.

The old browser analytical approximation remains in the source only as legacy/dead code; the Experiment button no longer calls it.
