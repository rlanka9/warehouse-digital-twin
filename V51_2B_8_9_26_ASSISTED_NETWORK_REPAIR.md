# v51.2B.8.9.26 — Assisted WMS Network Repair

Designer now turns WMS workload network diagnostics into editable repair suggestions.

- Each WMS workload gap is classified as `AUTO-SAFE`, `REVIEW`, or `BLOCKED`.
- `AUTO-SAFE` requires a forklift-compatible bridge of 10 ft or less with no wall or no-connect crossing.
- The diagnostic inspector provides **Accept Bridge** and **Reject** controls.
- **Accept All Safe Bridges** creates all currently safe suggestions in one action.
- Accepted repairs are ordinary editable Designer forklift paths with `network_role=repair_bridge`.
- Accepted/rejected decisions are persisted in `layout.assisted_network_repairs`.
- After repair, apply the warehouse to Simulation and re-import the reconciled WMS workload to recalculate network coverage.
