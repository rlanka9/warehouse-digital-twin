# v51.2 — AI-Assisted Spatial Master Builder

## v51.2A delivered in this package

The product no longer assumes WMS bin masters contain usable physical X/Y coordinates. v51.2A accepts LAGP-like CSV/XLSX data and infers the logical storage structure required for Designer mapping.

### Input
Typical SAP WM fields:
- `LGNUM` warehouse number
- `LGTYP` storage type
- `LGBER` storage section (optional)
- `LGPLA` storage bin
- X/Y coordinates are optional and may be blank

### Output
`warehouse-spatial-master-v1` separates three concerns:
1. WMS identity and logical structure — bin, storage type, aisle, position/bay, level, side
2. Physical geometry — X/Y/Z, populated only when known or later inferred from layout geometry
3. Operational access — Designer access node and travel edge

Every mapping carries method, confidence, status and the detected pattern. Low-confidence or unparseable bins go to a review queue rather than receiving invented coordinates.

### Spatial status lifecycle
`UNMAPPED → STRUCTURE_INFERRED → GEOMETRY_INFERRED → USER_CONFIRMED`

### Designer handoff
The Spatial Master page exports `designer_bin_mapping.csv` using the existing Designer mapping contract:
`rack, bay, level, bin_name, warehouse, storage_type, source_system`.

Candidate rack IDs are stable WMS-derived identifiers such as `ST400-A01`. Side/left-right is intentionally unresolved until v51.2B has drawing or numbering-rule evidence.

## UI
Start the Studio with `python run_studio.py`, open **Data / SAP**, then **AI Spatial Master**; or browse directly to `/spatial-master`.

## Next: v51.2B
Use the approved v51.2A structure plus a warehouse layout drawing to:
- identify physical rack blocks and aisle centerlines
- bind candidate WMS structures to rack faces
- place virtual bins from a few user-confirmed anchors
- generate X/Y/Z where appropriate
- snap each location to executable access nodes/travel edges
- persist mapping provenance/confidence and support user corrections

The published Spatial Master then becomes the stable bridge used by inventory snapshots, transfer orders/tasks, outbound, inbound and internal movements.
