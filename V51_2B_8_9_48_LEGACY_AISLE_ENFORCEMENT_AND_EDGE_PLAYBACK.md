# v51.2B.8.9.48 — Legacy aisle enforcement + edge-faithful playback

## Problem confirmed from the live PA2 screenshot
The saved legacy Designer warehouse contains many rack-serving travel paths but only six explicit traffic-control rectangles. Its applied graph also contains no semantic `physical_aisle_id` values on edges. Therefore most picking aisles were never protected by the capacity-1 aisle resource, even though later runtime locking logic was correct for aisles that were actually tagged.

A second issue made visual inspection misleading: worker playback interpolated over the complete `TRAVEL_BEGIN` planned route and could visually advance through an aisle while DES was waiting for a lock.

## Fix
- Every Designer `path_id` that owns rack-access edges is compiled as one canonical physical aisle when no semantic aisle identity exists.
- Canonical identity: `PATH::<path_id>`; occupancy group: `AISLE::PATH::<path_id>`.
- Explicit/semantic controlled-aisle configuration remains authoritative when present.
- Main/cross-aisle paths that do not serve racks are not automatically locked.
- Worker animation now uses actual `EDGE_ENTER`/`EDGE_EXIT` time intervals. During lock waits it holds at the last physically exited node.

## Validation against recovered warehouse
- 34 rack-serving aisle groups detected.
- 2,840 / 2,883 graph edges covered by canonical rack-aisle resources.
- Non-rack/main travel edges remain unrestricted.
- Full regression: 352 / 352 tests pass.
