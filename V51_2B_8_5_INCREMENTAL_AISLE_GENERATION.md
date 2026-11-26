# v51.2B.8.5 — Incremental Aisle Generation

Fixes sequential Spatial Master construction across zones.

## Problem
`Generate Virtual Bins` re-applied the complete anchor set against the complete WMS master. After generating one zone and then placing aisles in another zone, the workflow could appear to do nothing and gave no indication of generated vs pending anchors.

## New behavior
- Each placed aisle anchor is shown as **generated** or **pending**.
- `Generate Virtual Bins for Pending Aisles` processes only anchors that are not already present in the Spatial Master's layout mapping.
- New aisle geometry is merged into the existing Spatial Master; previously generated zones are retained.
- The status reports newly processed aisles, additional mapped bin locations, and total physical aisles.
- Backend layout mapping now supports incremental merge by stable `anchor_id` / `physical_aisle_id`.

Example supported sequence:
1. Place E aisles.
2. Generate E virtual bins.
3. Place P aisles.
4. Generate again.
5. Only P is generated; E remains unchanged.
