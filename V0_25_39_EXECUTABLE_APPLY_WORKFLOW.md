# v0.25.39 — Executable Apply Workflow

- Makes **Validate → Apply → Open Simulation** an enforced workflow.
- Open Simulation is disabled until the active warehouse has been applied.
- Apply creates a deep-copied runtime snapshot (`warehouse-simulation-runtime-v2`) so subsequent designer edits do not silently mutate the running package.
- Snapshot records eligible/total rack access, controlled aisles, routing nodes and directed edges.
- Network Simulation renders the authoritative applied layout: background, racks, paths, operational zones and rack access points, rather than only a bare graph.
- DES Run is disabled when no executable snapshot exists and displays a clear recovery message.
