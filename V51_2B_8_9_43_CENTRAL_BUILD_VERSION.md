# v51.2B.8.9.43 — Central Build Version

- Adds one authoritative product build constant in `studio/build_info.py`.
- Adds `/api/build-info` and exposes the build in `/api/health` without changing the legacy API version field.
- Product navigation displays the current build on every page using `app_nav.js`.
- Designer, AI Spatial Builder, Data / SAP, and reconciliation pages no longer hard-code milestone versions.
- Analytics/run JSON, WMS reconciliation diagnostics, WMS network diagnostics, Designer project exports, and simulation-ready WMS workload exports include build metadata.
- Future product build bumps require changing only `studio/build_info.py`.
