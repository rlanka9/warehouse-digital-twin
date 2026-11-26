# v51.2B.8.2 — Simple WMS Aisle Placement

## Product rule
One WMS aisle is one placement object.

WMS determines the aisle composition (positions, levels, bins, LEFT/RIGHT rack-face membership and storage-type mix). The layout determines where the aisle is physically located. The user only chooses whether the physical aisle is INTERNAL (racks on both sides) or EDGE (rack on one side), and for EDGE chooses LEFT or RIGHT.

## Workflow
1. Digest WMS spatial data and apply the confirmed Spatial Rule Profile.
2. Infer exact zone-scoped WMS aisles.
3. Select one WMS aisle.
4. Place its service-aisle centerline on the layout, manually or from drawing evidence.
5. Choose INTERNAL or EDGE. For EDGE, choose LEFT or RIGHT.
6. Generate rack faces, positions, levels and bins from WMS.
7. Show storage-type composition after construction; storage type does not drive aisle selection.
8. Opposite-side WMS bins on an EDGE aisle remain exceptions for review rather than being silently discarded or relocated.

## TE bin behavior
When the confirmed rule profile defines position parity, odd/even WMS positions resolve to LEFT/RIGHT rack faces of the same aisle. No adjacent-WMS-aisle pairing is used by the current UI.

## Compatibility
Legacy paired-aisle module behavior is retained in the backend only for older saved projects/tests. The current product UI always requests INDIVIDUAL aisle modules.
