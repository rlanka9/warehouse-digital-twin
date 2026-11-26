# v51.2B.8.9.16 — AI Spatial Builder Rename & Feature Audit

## Product naming
Top-level navigation label changed from **Spatial Build** to **AI Spatial Builder**. The route remains `/spatial-master`.

## Verified AI Spatial Builder capability inventory
- WMS bin master import (SAP / other WMS; CSV/XLSX)
- WMS digest and location grammar discovery
- Plain-language company/warehouse spatial rule teaching
- AI-assisted rule-profile proposal
- User confirmation and deterministic application of rule profile
- Rule-profile reuse/import/export
- Optional zone strategy and hierarchy generation
- WMS aisle / position / level / side inference
- Exception detection and persisted classification for special locations
- Warehouse drawing/background import
- Drawing scale calibration using two known points
- Drawing evidence / aisle-label reconciliation
- Printed aisle-sequence evidence without OCR
- Zone-scoped aisle domains
- Drawing-guided aisle reconstruction and order
- Parametric aisle module generation
- Mixed storage types within one physical aisle
- Independent physical aisle identity / capacity constraints
- Incremental aisle placement and virtual-bin generation
- Actual WMS bin identity preservation
- Physical coordinates + operational access-node generation
- Spatial mapping export
- Exact scale/background/geometry handoff to Designer
- Server-side Designer project handoff
- Designer-side spatial aisle geometry adjustment/drag support

## End-to-end product flow
1. **Data / SAP** — load/prepare WMS data and choose Generated vs Real WMS demand.
2. **AI Spatial Builder** — create the canonical physical Spatial Master from WMS spatial master + drawing + confirmed rules.
3. **Designer** — complete executable network, operational zones, process scope and resource constraints.
4. **Data / SAP Reconciliation** — when Real WMS is selected, reconcile actual WMS workload locations to the current Spatial/Designer model and review AI suggestions.
5. **Simulation** — execute either reconciled Real WMS workload or Generated demand against the same validated warehouse.

### Design principle
Real WMS identity is never silently replaced. AI suggestions are advisory; exact WMS bin identity remains authoritative.
