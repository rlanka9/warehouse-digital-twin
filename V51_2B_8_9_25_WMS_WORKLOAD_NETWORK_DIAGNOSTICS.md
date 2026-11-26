# v51.2B.8.9.25 — WMS Workload Network Diagnostics

Adds workload-driven network validation after importing a simulation-ready WMS workload.

## Simulation
- Shows WMS Network Coverage after workload import.
- Separates Spatial reconciliation coverage from executable travel-network coverage.
- Groups excluded TO rows by physical aisle/rack group and root cause.
- Reports forklift graph component count and primary rack-access coverage.
- Suggests the nearest bridge from disconnected components to the primary forklift network.
- Exports the diagnostic as JSON.
- Opens the same diagnostic in Designer.

## Designer
- Adds **Load WMS Coverage Diagnostic** under Network.
- Highlights affected racks in red.
- Adds real-WMS workload issues to the existing Network Diagnostics inspector.
- Shows affected TO-row counts, cause, suggested bridge, and gap distance.
- `?wmsdiag=1` automatically loads the latest workload diagnostic.

## Diagnostic causes
- `BIN_NOT_IN_APPLIED_MODEL`
- `NO_RACK_ACCESS_NODE`
- `DISCONNECTED_COMPONENT`
- `DIRECTION_OR_START_REACHABILITY`
- `RUNTIME_ROUTE_FILTERED`

The diagnostic never changes WMS bin identity or teleports workload. It identifies model fidelity gaps that must be corrected in Designer.
