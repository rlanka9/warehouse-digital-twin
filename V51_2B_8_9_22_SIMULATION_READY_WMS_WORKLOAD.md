# v51.2B.8.9.22 — Simulation-Ready WMS Workload

- Reconciliation exports matched TO rows as `warehouse-real-workload-v1`.
- Export contains resolved WMS bin identity and Spatial access metadata.
- Simulation imports the workload directly from JSON.
- Import validates the workload against the currently applied Designer travel graph.
- Rows that are spatially matched but not reachable in the applied graph are excluded and reported.
- Synthetic demand controls are disabled while imported Real WMS workload is active.
- User can switch back to Generated Demand without altering the warehouse layout.
