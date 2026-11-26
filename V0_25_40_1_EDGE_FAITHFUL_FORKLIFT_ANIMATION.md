# v0.25.40.1 — Edge-Faithful Forklift Animation

- Applied designer graph is authoritative for live forklift geometry.
- Removed calibrated/schematic path substitution from designer live runtime.
- DES now exposes the exact current graph edge, direction, timestamps and progress.
- Forklift position interpolates only on the current graph edge.
- Live UI highlights the current edge and draws the route as graph-node geometry.
- No PADC layout changes.
