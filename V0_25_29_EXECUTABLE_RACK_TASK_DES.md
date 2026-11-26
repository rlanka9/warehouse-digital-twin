# v0.25.29 — Executable Rack Task DES

- Converts order demand into tasks at actual `rack_access` graph nodes rather than arbitrary intersections.
- Uses configured forklifts as persistent DES workers when forklift supply is available.
- Routes each task staging → rack access stops → staging over the designer travel graph.
- Honors edge capacity, edge speed limits, travel modes, and controlled-aisle locks through TrafficManager.
- Filters task destinations to rack access points reachable in the forklift graph.
- If the Pack/Drop IN connector is not yet connected to the main forklift component, the DES uses the nearest node in the largest rack-serving forklift component and reports the fallback explicitly.
- Network Simulation now reports task count, traffic waits, blocked minutes, actor/worker count, and reachable rack-access coverage.
