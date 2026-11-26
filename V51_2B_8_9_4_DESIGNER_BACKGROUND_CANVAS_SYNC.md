# v51.2B.8.9.4 — Designer Background / Canvas Coordinate Sync

## Problem
Spatial Builder and Designer shared rack coordinates, but Designer's SVG background image retained its original hard-coded 1000 x 650 element size. Imported Spatial projects can use a different canvas size, so the background and the imported rack/aisle geometry were rendered in different coordinate frames. A blank/gray strip on the right side of the Designer canvas was a visible symptom.

## Fix
- `hydrateBackground()` now synchronizes the SVG background image width and height with `model.canvas.width_px` and `model.canvas.height_px`.
- The SVG image explicitly uses `preserveAspectRatio="none"`, matching Spatial Builder's canvas `drawImage(..., canvas.width, canvas.height)` behavior.
- The SVG intrinsic width/height are synchronized with the imported canvas.
- `100%` zoom now uses the active warehouse canvas dimensions rather than hard-coded 1000 x 650 values.

## Contract
Spatial Builder and Designer now use the same drawing coordinate frame:
1. same canvas pixel dimensions,
2. same stretched background extent,
3. same rack/aisle x/y/w/h coordinates.

Physical `feet_per_px` remains a separate calibration used for distances and simulation.
