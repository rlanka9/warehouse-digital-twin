# v51.2B.1 — WMS-Driven Hierarchical Layout Builder

## Purpose
Build the Designer spatial model from WMS bin identity and a warehouse drawing without requiring maintained WMS X/Y coordinates.

## Product rule
The hierarchy is selectable per warehouse. Zone is optional.

Supported zone interpretations:
1. Explicit WMS Zone / Area field, when present.
2. Bin-prefix grouping, useful for conventions such as E / W / P / R.
3. Storage Section grouping (for SAP WM, e.g. LGBER), when operationally meaningful.
4. No Zone — begin at Storage Type.

## Hierarchy
Zone (optional) -> Storage Type -> Aisle -> Rack Face -> Position/Bay -> Level -> Bin

The user selects only the trusted upper hierarchy and physical aisle/rack face. Position, level and individual bin geometry are generated from WMS identities beneath that selection.

## Workflow
1. Import CSV/XLSX WMS bin master.
2. Digest dimensions and naming patterns.
3. Choose zone strategy or No Zone.
4. Review generated hierarchy and counts.
5. Load warehouse drawing.
6. Select Zone/Storage Type/Aisle and LEFT/RIGHT/CENTER rack face.
7. Draw a two-point service-aisle centerline.
8. Generate all matching virtual bin coordinates and access points.
9. Repeat for additional aisles.
10. Export Spatial Master / mapping; later v51.2C validates and publishes against the authoritative Designer travel graph.

## Geometry semantics
The two-point anchor is the operational service-aisle centerline. Physical bin coordinates are offset to the chosen rack face; executable access coordinates remain on the aisle centerline. Levels are represented in Z. Missing combinations in WMS data remain missing; the builder does not fabricate nonexistent bins.

## PADC validation
The existing R-zone LAGP extract was used as a real-data check:
- 4,210 WMS rows read
- 4,191 structurally usable rack/bin locations
- WMS X/Y recognized as unmaintained (0/0 population)
- Bin prefix and Storage Section are both selectable hierarchy candidates
- 19 exceptional/nonstandard locations remain in review rather than being forced into geometry

## Changed components
- `warehouse_des/spatial_master.py`: optional zone inference + selectable hierarchy tree.
- `warehouse_des/layout_mapping.py`: hierarchy-selector based geometry mapping.
- `studio/app.py`: hierarchy API.
- `studio/static/spatial_master.html`: cascading hierarchy UI and generated-bin overlay.
- `tests/test_v0512_spatial_master.py`: hierarchy tests.
- `tests/test_v0512b_layout_mapping.py`: selector-to-geometry tests.
