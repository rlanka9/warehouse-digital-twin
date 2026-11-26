# v51.2B.8.9.32 — Aisle/Main-Path Topology Normalization

## Problem
The Designer graph compiler previously created junctions only for true interior segment intersections. Path endpoints were excluded by the intersection test. As a result, an aisle endpoint that visually touched or sat a few feet from a main/cross travel path could remain a separate graph component even though the layout intent was that the aisle was connected.

## Fix
`buildGraph()` now performs a safe topology-normalization pass for aisle-like paths before graph edges are emitted.

An aisle endpoint is auto-joined when:
- the source is an aisle path / physical aisle;
- a compatible non-aisle target path is within 10 ft;
- source and target share a travel mode;
- the bridge does not cross a wall;
- the bridge does not cross an explicit no-connect marker;
- the target is not the same physical aisle.

The target path is split at the projected junction point and the graph receives a bidirectional virtual topology connector. The warehouse drawing/rack geometry is not moved or rewritten.

## Auditability
The compiled travel graph now includes:

`topology_normalization.enabled`
`topology_normalization.tolerance_ft`
`topology_normalization.join_count`
`topology_normalization.joins[]`

Each join records the source path, target path, endpoint index, compatible modes, and gap in feet.

Validate Layout also reports the number of topology joins.

## Safety
No automatic join is created across walls or explicit no-connect crossings. Other aisle paths are not used as automatic targets, reducing accidental aisle-to-aisle shortcuts. Ambiguous or larger gaps remain visible to Network Diagnostics / WMS Network Repair.
