# v51.2B.7 — Drawing-Guided Aisle Reconstruction

## Purpose
Use the raw warehouse layout as a second structural source, not merely a background image. WMS remains authoritative for bin identity/composition; the drawing provides physical aisle labels, order, orientation, and suggested placement.

## Recommended flow
1. Digest WMS bin master.
2. Choose zone interpretation (or No Zone).
3. Select the zone and read WMS aisles.
4. Load the raw warehouse layout.
5. Mark the rack/zone analysis region (recommended where aisle numbers repeat elsewhere).
6. Analyze or manually confirm printed aisle labels.
7. Reconcile drawing labels against WMS aisle IDs.
8. Build Drawing-Guided Aisle Plan.
9. Review detected orientation and physical drawing order.
10. Select a WMS aisle; preview its WMS-derived 3D aisle module.
11. Use the suggested placement or place/adjust manually.
12. Review mixed storage-type composition, assign storage profiles, then generate/publish geometry.

## Important semantics
- Drawing labels are evidence, not authority.
- WMS remains the source of bin identity, positions, levels, and mixed storage-type composition.
- A drawing label is only used automatically when reconciliation is unambiguous.
- A zone/rack analysis region is used to infer the aisle span; without one, the system can infer order but does not invent line endpoints.
- Suggested placements remain unconfirmed until accepted/reviewed by the user.
- Every physical aisle remains an independent operational resource/lock.

## Example
If the selected E-zone region contains drawing labels from left to right:

`8 7 6 5 4 3 2 1 0`

and WMS contains aisles `A00..A08`, the reconciliation can propose:

`A08 → A07 → ... → A00` from left to right.

For vertical rack aisles, the label X coordinate suggests the aisle centerline and the selected region supplies its Y span.

## New API
`POST /api/spatial-master/layout-evidence/plan`

Input:
- drawing/WMS reconciliation result
- generated aisle modules
- optional analysis region

Output:
- aisle orientation
- drawing order
- numbering direction
- per-aisle suggested start/end placement
- user-confirmation requirement
