# v0.16 — Continuous Shift Simulation

The showcase no longer ends when the initial workload drains.

- Default simulation horizon: 8-hour shift.
- Selectable horizons: 1h, 4h, 8h, 12h, 24h.
- Orders continue arriving for the entire horizon.
- Scenario controls alter the demand arrival interval.
- If demand temporarily drains, resources return to Pickers Zone and wait.
- New orders dispatch idle resources again.
- The simulation stops only at the configured horizon (or when manually paused).
- At the horizon the UI reports `SIMULATION COMPLETE`.
- Reset is required to start a new shift after completion.
- Dashboard adds Orders Arrived and Shift Progress.

This makes queue growth, utilization, aisle contention, connector waits and throughput observable across a realistic shift.
