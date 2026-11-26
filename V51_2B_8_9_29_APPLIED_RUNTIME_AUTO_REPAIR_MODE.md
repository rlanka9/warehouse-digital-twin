# v51.2B.8.9.29 — Applied Runtime Auto WMS Repair Mode

Fixes a Designer handoff issue where the applied warehouse was restored but the WMS Network Repair panel could remain hidden if the `wmsdiag` query flag was lost or normalized.

## Change
- Any Designer session restored from `applied_runtime=1` now automatically enters WMS repair mode.
- The latest server-side WMS network diagnostic is loaded automatically.
- The right sidebar is forced open and the WMS Network Repair panel is shown before the diagnostic loads.
- `wmsdiag=1` remains supported but is no longer required for Simulation → Designer repair handoff.
