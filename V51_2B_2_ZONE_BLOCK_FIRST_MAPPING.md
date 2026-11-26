# v51.2B.2 — Zone / Block First WMS Layout Mapping

## Goal
Create Designer geometry from the WMS hierarchy with minimal drawing interaction. The normal path is now block-first; single-aisle mapping remains available for exceptions.

## Workflow
1. Digest WMS bin master.
2. Select zone interpretation (explicit WMS zone, bin prefix, storage section, or No Zone).
3. Select Zone (optional) → Storage Type.
4. Choose how WMS aisle values map to physical aisles:
   - INDIVIDUAL: one WMS aisle value = one physical service aisle.
   - PAIRED: adjacent WMS aisle values are opposite rack faces around one physical service aisle.
5. For PAIRED mode choose side rule. PADC's known convention is Odd=RIGHT, Even=LEFT.
6. Mark only four points on the drawing: first aisle start/end, last aisle start/end.
7. The engine interpolates every intermediate service aisle, binds WMS rack faces to LEFT/RIGHT, and generates position/level/bin geometry.
8. Review the overlay and generate the Spatial Master. Single-aisle mode can correct exceptional aisles.

## Safety / fidelity rules
- WMS 0/0 coordinates are still treated as unmaintained geometry when the dataset population indicates this.
- No unobserved WMS bin combinations are created.
- Intermediate geometry is marked LAYOUT_INFERRED unless human-confirmed.
- The block mapper does not fabricate travel-edge IDs; network snapping remains v51.2C.
- Zone remains optional and is a selectable interpretation of WMS data, not a universal requirement.

## APIs
- POST `/api/spatial-master/block/plan`
- POST `/api/spatial-master/block/generate`

## PADC relevance
For PADC-style paired rack faces, the WMS aisle sequence can be paired as 01/02, 03/04, etc. One zone/storage-type block can therefore be created by identifying only the first and last physical service aisles on the warehouse drawing.
