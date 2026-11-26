# v51.2B.8.9.2 — Spatial / Designer Scale Consistency

## Problem
Spatial Master placed geometry in raw drawing pixels, while the Spatial→Designer compiler hard-coded `feet_per_px = 1`. Physical rack depth and aisle width are stored in feet, so Designer could render the same aisle/rack at a different apparent size than Spatial Builder.

## Fix
- Added two-point Drawing Scale calibration to Spatial Master.
- Stores `spatial_calibration.feet_per_px` on the Spatial Master.
- Spatial aisle placement converts physical aisle width + rack depth to image-pixel rack-face offset using the calibrated scale.
- Spatial→Designer compilation transfers the same `feet_per_px` instead of forcing `1.0`.
- API compiler also falls back to `master.spatial_calibration.feet_per_px`.
- Background image, canvas pixel dimensions, and physical scale now travel together as one coordinate contract.

## Physical rule
Rack-face center offset from the aisle centerline is:

`aisle_width / 2 + rack_depth / 2`

converted from feet to drawing pixels using `feet_per_px`.

## Existing generated geometry
Geometry generated in older builds used the previous authoring offset and is not automatically repositioned merely by calibrating. Calibrate the drawing and regenerate/re-place affected aisles once. New aisle placements use the calibrated scale directly.
