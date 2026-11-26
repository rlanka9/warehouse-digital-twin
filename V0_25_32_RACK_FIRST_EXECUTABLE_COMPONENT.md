# v0.25.32 — Rack-First Executable Component

- Selects the primary executable network by the connected component containing the most rack-access nodes.
- Pack/Drop no longer incorrectly anchors component selection.
- Reports Pack/Drop as CONNECTED or FALLBACK STAGING relative to the primary rack-serving component.
- Synthetic demand is restricted to rack access locations in the primary component.
- Disconnected sections and unbound controlled aisles remain warnings for the synthetic run.
- Directed one-way edges remain intact for DES routing; component discovery is only used to choose the physical rack-serving region.
