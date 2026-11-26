# v51.2B.8.9.3 — Exact Spatial → Designer Geometry Contract

## Problem
Spatial Builder and Designer could show different rack/aisle sizes because Designer reconstructed rack rectangles from WMS bin extents, bay pitch, rack depth, and scale after import.

## Change
- Spatial aisle generation now persists the exact rack-face rectangle (`x`, `y`, `w`, `h`, orientation) associated with each placed physical aisle.
- Spatial Builder renders those persisted rack rectangles on top of the source drawing.
- Spatial→Designer compilation imports the persisted rectangles directly.
- Designer no longer recalculates rack size when exact Spatial geometry is available.
- WMS bin identities, storage-type attributes, access points, and physical-aisle IDs remain unchanged.
- Physical calibration is still carried for simulation units, but visual alignment no longer depends on re-deriving rack geometry.

## Product rule
One geometry, two views: geometry placed and reviewed in Spatial Builder is the same geometry opened in Designer.
