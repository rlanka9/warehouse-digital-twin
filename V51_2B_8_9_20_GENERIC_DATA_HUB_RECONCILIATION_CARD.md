# v51.2B.8.9.20 — Generic Data/SAP Hub + Reconciliation Capability

- Restores the proven warehouse capability-hub layout as the Data / SAP landing page.
- Removes product-facing PADC/PA2 branding and hard-coded PA2 workspace defaults from the hub.
- Keeps AI Spatial Builder as capability 3 and preserves its separate top-level navigation.
- Adds capability 7: WMS ↔ Spatial Reconciliation.
- Reconciliation opens as a secondary Data/SAP workflow at `/data/reconcile`; it does not replace the hub.
- Adds generic `/api/workspace/status` for workspace readiness; legacy `/api/padc/status` remains only as a compatibility alias.
- Adds regression coverage to prevent reintroduction of visible PADC/PA2 hub branding.
