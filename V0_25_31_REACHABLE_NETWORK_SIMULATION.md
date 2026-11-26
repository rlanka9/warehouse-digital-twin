# v0.25.31 — Reachable-Network Synthetic Simulation

Validation now separates true simulation blockers from warnings.

## Blocking
- No travel graph.
- Operational/Drop zone missing its required input connection.
- No rack access locations reachable from the executable component.

## Warning only
- Disconnected network sections outside the executable component.
- Unreachable rack access locations; synthetic demand excludes them.
- Controlled-aisle regions with no compatible path; they are reported by name but do not block the first synthetic run.
- Incomplete transfer points not needed by the synthetic forklift run.
- Unconnected stations.

`Apply to Simulation` packages `simulation_readiness` metadata and marks the runtime as `reachable_network_only`. The DES continues to use its reachability compiler, so it does not create synthetic tasks for unreachable rack/bin locations.
