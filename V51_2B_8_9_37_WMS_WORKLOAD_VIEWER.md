# v51.2B.8.9.37 — WMS Workload Viewer

Adds a read-only workload inspection and traceability view to Unified Live Simulation.

## Simulation UI
- `View Imported WMS Workload` from the Data Source card.
- Displays imported WM task rows with TO, item, material, movement, source/destination storage type and bin, historical release minute, spatial reconciliation status, spatial access node, network status, DES status and assigned resource.
- Search across workload fields.
- Filter by DES lifecycle status.
- Export the currently visible rows to CSV.
- Summary counters for Imported, Executable, In Progress and Completed.

## Traceability
Rows are initialized from the authoritative preserved WMS workload and overlay live DES lifecycle state by transfer order:
`WAITING_FOR_RELEASE -> RELEASED -> ASSIGNED -> IN_PROGRESS -> COMPLETED`.
Network-excluded rows remain explicitly marked `EXCLUDED`.

## API
- `GET /api/designer/runtime/wms-workload`
- Read-only endpoint exposing current imported workload and network/spatial summary.

## Validation
- Python server compile: passed.
- Simulation JavaScript syntax: passed.
- Full regression suite: 332 passed.
