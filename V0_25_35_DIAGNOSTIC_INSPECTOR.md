# v0.25.35 — Diagnostic Inspector

Adds an actionable network diagnostic inspector to the Warehouse Layout Designer.

## Changes
- Shows Issue N of M, object, why the issue exists, nearest compatible primary-network path, gap distance, and suggested fix.
- Draws a red ISSUE/PACK IN marker and green CONNECT HERE marker with a dashed line between them.
- Disconnected components identify the closest endpoint-to-primary-network connection candidate.
- Pack/Drop diagnostics use the operational IN port and respect its configured travel mode.
- Controlled-aisle diagnostics show the nearest compatible primary-network path.
- Reuses the cached diagnostics from v0.25.34; cycling issues does not rebuild the graph.

## Validation
- JavaScript syntax: passed (`node --check`).
- Python regression suite: 170 passed.
