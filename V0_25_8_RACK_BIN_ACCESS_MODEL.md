# v0.25.8 — Rack / Bin Access Model

## Added
- Rack creation asks for horizontal columns/bays and vertical rows/levels.
- Rack geometry visibly renders bay and level divisions.
- Rack orientation supports horizontal or vertical bay progression.
- Optional service-side configuration. Side A and Side B can independently be Any, Picker, Forklift, AMR, or None.
- Automatic rack access-point generation when a travel path is within the configured detection distance.
- Access points are generated per bay/column, carry the rack ID, bay, side, level count, path ID and path modes.
- Access points are regenerated when racks move/resize/change bay count or paths move/change.
- Generated access points are visible on the layout and linked to the rack face.
- Travel graph v1.1 now includes rack_access nodes and connector edges, and splits the travel segment at access points so they are routable DES nodes.

## Spatial semantics
Rack -> Bay/Column -> Level/Row -> Service Side -> Access Point -> Travel Network.

The moving resource routes to the rack access point. Vertical level is metadata for future lift/handling-time logic rather than a separate floor-travel coordinate.

## Compatibility
Existing racks are migrated in memory with defaults. Service-side restrictions are OFF by default, so legacy layouts continue to behave permissively.
