# v0.19.1 — Warehouse Canvas Layout Fix

The main CSS grid used the browser default `align-items: stretch`.
The right-side Key Metrics/Event Stream/Selected Entity stack is taller than the
warehouse SVG, so the left floor card stretched to the same row height and produced
a large blank region below the warehouse.

Fix:
- `.main` now uses `align-items:start`
- `.floorwrap` uses `align-self:start;height:max-content`

The bottom dashboard row now starts after the actual warehouse canvas instead of
after the taller right-side column.

No DES, demand, supply, routing, dwell, queue, or timing logic changed.
