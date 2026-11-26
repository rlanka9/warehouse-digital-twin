# v51.2B.8.9.44 — Persistent User Data Across Upgrades

- Simulation run history and observed AS-IS baseline now live outside the versioned application directory.
- Default user data root: `~/WarehouseDigitalTwinData` (Windows: `C:\\Users\\<user>\\WarehouseDigitalTwinData`).
- Override with `WDT_DATA_DIR` or `WAREHOUSE_TWIN_DATA_DIR`.
- Existing `.studio_state/simulation_runs` and observed baseline data are migrated when discovered.
- Sibling extracted build folders are scanned for legacy product state and unique run files are copied without overwriting duplicates.
- Automated pytest runs are isolated under `.studio_test_state` and never use the user-visible run library.
- `/api/data-location` exposes the active data paths and migration result.
- The Runs page displays the active persistent data root.
