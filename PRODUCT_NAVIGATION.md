# Product Navigation

Primary application routes:

| Area | Route | Purpose |
|---|---|---|
| Studio | `/` | Main warehouse simulation studio |
| Design | `/designer` | Warehouse layout and travel-network authoring |
| Simulate | `/simulation` | Live/network simulation and resource playback |
| Replay | `/replay` | Historical SAP WM replay capability hub |
| Experiments | `/experiments` | Scenario and capacity experiments |
| Data / SAP | `/data` | SAP WM data foundation and workspace readiness |
| Analytics | `/analytics` | Operational warehouse analytics |

The shared top navigation is implemented by `studio/static/app_nav.js` and loaded by all existing Studio HTML pages. Legacy routes are preserved as aliases for backward compatibility.
