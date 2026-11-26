# v51.2B.8.9.21 — Independent WMS ↔ Spatial Reconciliation

Reconciliation is now an independent Data/SAP capability rather than a simulation-input workflow.

Inputs:
1. Exported `Warehouse_Spatial_Designer_Project.warehouse` (or compatible JSON project)
2. SAP WM LTAK/LTAP-style XLSX/CSV TO extract

The browser reads the selected Spatial project, extracts a compact WMS bin master, parses the WM workload, and sends both explicitly to the reconciliation API. No active Designer session, persisted Spatial context, or applied Simulation warehouse is required.

Outputs:
- task/bin resolution coverage
- exact matches and storage-type warnings
- unresolved bins
- AI-assisted candidate matches / special-location classifications
- exception CSV
- full reconciliation JSON

The Data/SAP Capability Hub remains the landing page; card 7 opens this standalone utility.
