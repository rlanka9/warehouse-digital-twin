# v51.2B.8.9.15 — Data/SAP Pre-Apply Reconciliation

## Purpose
Real SAP WM workload preparation must not depend on applying the warehouse to the DES runtime. Data/SAP now reconciles WMS task bins against the current Designer/Spatial bin master before runtime apply.

## Workflow
1. Build or load Spatial Master / Designer warehouse.
2. Open Data / SAP.
3. The page detects the current Designer project from browser storage.
4. Choose Real WMS Data and upload SAP WM workload.
5. Parse WMS rows and reconcile source bins against the current Designer/Spatial bins.
6. Review AI-assisted suggestions and exceptions.
7. Mark Real WMS workload ready.
8. Apply the warehouse to Simulation only when ready to execute DES.
9. Runtime inherits the selected reconciled Real WMS workload when the warehouse identity matches.

Generated Data remains selectable at any time. A warehouse still must be applied before any DES execution.

## Safety / fidelity
- Exact WMS bin identity remains authoritative.
- No silent nearest-bin substitution.
- Prepared WMS workload is stored independently of the applied runtime snapshot.
- Applying a different warehouse will not silently attach a mismatched real-data workload.

## Validation
271/271 regression tests passing.
