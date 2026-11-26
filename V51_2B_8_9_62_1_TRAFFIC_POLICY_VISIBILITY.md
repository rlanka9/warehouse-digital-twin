# v51.2B.8.9.62.1 — Phase 1: Traffic policy visibility

Simulation displays the authoritative compiled traffic configuration returned by `/api/designer/live/start`, including separation, default dwell, approach speed, enabled and compiled control-point counts, and right-of-way metadata. Startup, missing configuration, and blocked or failed execution have explicit states. The underlying traffic manager is unchanged. Right-of-way priority is metadata, not an enforced priority scheduler. Headway remains a segment-clearance model, not continuous vehicle-footprint separation.

Parking authoring, distinct starting nodes, parking preflight, and control-point validation are deferred to later phases.

Verification: 391 pytest tests and Node.js inline simulation script syntax check. No browser end-to-end or customer warehouse validation performed.
