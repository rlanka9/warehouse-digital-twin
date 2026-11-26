# v51.2B.8.9.35 — Network Completeness + WMS Execution Gate

## Purpose
Complete the validation loop before advancing the warehouse simulator toward a live digital twin.

The runtime must no longer treat the largest reachable network component as sufficient for a production/WMS-driven simulation. Physical network completeness is validated first, followed by workload-specific WMS executability.

## Designer changes
- `Validate Layout` is **BLOCKED** while any rack-access location remains outside the primary forklift-serving network.
- The former `READY FOR SYNTHETIC SIMULATION` status is replaced by:
  - `NETWORK COMPLETE · READY TO APPLY`, or
  - `BLOCKED · NETWORK REPAIR REQUIRED`.
- The persistent right-side Network Repair panel now reports physical network completeness even before a WMS diagnostic exists.
- The user is directed to **Analyze Network** first, step through disconnected components, and repair the physical graph before WMS validation.
- Applied runtime metadata records `complete_network_required` instead of reachable-subset semantics.

## WMS changes
- A simulation-ready WMS workload is preserved as the authoritative **source workload** before network filtering.
- When the same warehouse is re-applied after a Designer network repair, the preserved WMS workload is automatically revalidated against the new graph.
- No manual re-import is required after each repair/apply cycle.
- WMS runtime state records:
  - `source_task_count`
  - `task_count` (currently executable)
  - `network_excluded_count`
  - `network_ready`
  - `network_coverage_pct`
- A workload with zero executable rows can still be loaded for diagnostics/repair rather than failing before the user can inspect the problem.

## Simulation gate
- Real-WMS DES is blocked whenever `network_ready == false`.
- The UI shows executable rows versus the full spatially reconciled source workload.
- The WMS Network Coverage diagnostic remains available to open in Designer.
- DES becomes runnable only after WMS network coverage reaches 100%.

## Intended validation sequence
1. Build / import Spatial Master.
2. Compile physical travel network.
3. Analyze and repair until all required rack access locations are connected.
4. Apply the complete network to Simulation.
5. Import/reconcile real WMS workload.
6. Inspect WMS Network Coverage.
7. Repair any direction/start/runtime-specific WMS gaps in Designer.
8. Re-apply; the preserved WMS workload is revalidated automatically.
9. Run DES only when WMS network coverage is 100%.

This establishes the deterministic foundation needed before adding live digital-twin state synchronization.
