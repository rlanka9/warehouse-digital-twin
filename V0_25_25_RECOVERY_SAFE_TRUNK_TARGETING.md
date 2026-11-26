# v0.25.25 — Recovery-Safe Trunk Targeting

Built from the stable v0.25.22 Operational / Drop Zones baseline after a v0.25.23 persistence regression.

## Changes
- Corrected warehouse binding order: active warehouse layout is bound before any collection normalization.
- Non-destructive migration: existing paths receive `network_role: normal` only when missing.
- Path Network Role property: Normal, Aisle, Trunk, Connector.
- `Connect to Nearest Compatible Trunk` action for a selected aisle path.
- Existing manual aisle-to-trunk and aisle-mouth workflows retained from v0.25.22.
- Autosave integrity guard blocks overwriting a previously populated warehouse with an unexpectedly empty warehouse.
- Last non-empty project snapshot is retained in browser storage.

## Recovery baseline verification
The supplied Warehouse_Simulation_Portfolio.warehouse.json was inspected without modification:
- NYDC: 1 zone, 7 racks, 6 walls, 23 paths, 7 stations, 2 transfers.
- PADC: 18 racks, 36 paths, 1 operational zone, 6 traffic controls.

## Recommended recovery workflow
1. Start v0.25.25.
2. Load the saved Warehouse_Simulation_Portfolio.warehouse.json using Load Project File.
3. Confirm NYDC/PADC objects are visible.
4. Save a new project file before continuing edits.
5. Mark the central forklift path as Network Role = Trunk, Apply Changes.
6. Select an aisle and use Connect to Nearest Compatible Trunk.

## Validation
- JavaScript syntax: passed (`node --check`).
- Python/backend regression suite: 170 passed.
