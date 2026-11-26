# v51.2B.8.9.36 — Physical Network Repair Loop

Completes the pre-WMS network repair workflow introduced by the network-completeness gate.

- Physical disconnected components are now first-class assisted-repair issues before WMS data is loaded.
- The right-side Network Repair / WMS Coverage panel enables Accept Bridge / Reject for physical component issues.
- `Accept All Safe Bridges` now bulk-accepts AUTO-SAFE physical component bridges when no WMS diagnostic is active.
- 10–30 ft clear gaps remain REVIEW and require explicit acceptance; wall/no-connect crossings remain BLOCKED.
- Once the physical network is complete, the same panel transitions to WMS workload repair mode.
- Accepted physical repairs are persisted as editable `repair_bridge` paths and participate in subsequent graph compilation.
