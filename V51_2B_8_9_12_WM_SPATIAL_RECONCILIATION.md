# v51.2B.8.9.12 — SAP WM ↔ Spatial Reconciliation

Adds production-workload spatial readiness directly to Designer.

## Behavior
- Import SAP WM TO/LTAP-style `.csv` or `.xlsx` from **Bin Mapping → Reconcile SAP WM TOs ↔ Spatial Bins**.
- Parser recognizes `VLPLA`/`Source Bin`, `NLPLA`/`Dest. Bin`, WM storage types, TO, item, movement type, material and delivery fields.
- Comparison uses the **currently loaded warehouse's Spatial/Designer bins**, never a stale external Designer project.
- WMS bin identity is the primary key. A storage-type mismatch is surfaced but the bin is still considered spatially resolved when the exact WMS bin ID exists.
- Outbound interim/dynamic destination storage types in the `9xx` range (for example `916`) are classified as `INTERIM_DYNAMIC_DESTINATION` instead of false physical-bin misses.
- Unresolved source-bin statuses are explicit: `MISSING_FROM_SPATIAL` or `NAMING_MISMATCH`.
- Reconciliation summary and detailed rows are persisted under `warehouse.wm_spatial_reconciliation` in the project.
- Export produces a CSV of unresolved/mismatch records for correction.

## Product rule
A production task may execute spatially only when its required physical source/destination WMS location resolves against the loaded Spatial Master. The runtime must not substitute a nearest/random bin.
