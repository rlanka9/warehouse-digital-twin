# v51.2B.8.9.13 — Data / SAP Real WMS Input Workflow

## Product flow

Simulation demand source is now selected from **Data / SAP**:

- **Generated Data** — existing configured demand generator.
- **Real WMS Data** — SAP WM workload is mandatory and must be reconciled against the currently applied Spatial/Designer warehouse.

## Real WMS workflow

1. Apply the warehouse from Designer to Simulation.
2. Open **Data / SAP**.
3. Select **Real WMS Data**.
4. Upload an LTAK/LTAP-style CSV/XLSX extract.
5. The app parses the WM source bins and compares them with WMS bin identities in the applied Spatial model.
6. Exact WMS bin identity resolves the task. Storage-type differences remain warnings rather than false missing-bin errors.
7. Unresolved rows receive AI-assisted suggestions based on normalized identity, bin grammar, similarity, zone and storage-type context. Suggestions are advisory and must be accepted by the user.
8. Remaining unresolved rows block readiness unless the user explicitly chooses **Run resolved tasks only**.
9. Ready real workloads remain cached while the active source is toggled between Generated and Real WMS.
10. Simulation displays the active source. Synthetic demand controls are disabled while Real WMS is selected.

## DES integration

Reconciled WM rows retain the original WM bin identity and resolved Spatial access node. Runtime groups rows by Transfer Order and generates historical WarehouseOrder entities using the reconciled access nodes. If explicit TO creation timestamps are unavailable, the parser uses confirmation timestamps as the release-time proxy and reports that basis in the Data / SAP UI.

## PADC validation

Using `LTAK_LTAP_PA2.XLSX`, Nov 18 2026 06:00–14:00, against the current Warehouse Spatial Designer project:

- 740 outbound WM task rows
- 730 resolved
- 10 unresolved
- 98.6% spatial coverage
- Unresolved source bins: C080406, C083305, C090705, C161102, HOLDBIN$89, L010615B

## Regression

267 tests passing.
