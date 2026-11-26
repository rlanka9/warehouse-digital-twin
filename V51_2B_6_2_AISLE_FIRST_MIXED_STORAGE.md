# v51.2B.6.2 — Aisle-First Builder with Mixed Storage Types

## Product correction
Storage Type is no longer a prerequisite for constructing an aisle.

The aisle-builder hierarchy is now:

**Zone (optional) → WMS Aisle → Position / Bay → Level → Bin**

After an aisle is built, the application analyzes the storage types actually present in that aisle and exposes them as a post-build composition. Physical rack/storage profiles are then assigned per storage type.

## Why
A physical aisle may contain bins from multiple WMS storage types. Filtering by Storage Type before selecting the aisle fragmented one physical aisle into artificial pieces and made layout construction unnecessarily complex.

## Workflow
1. Digest WMS bin master.
2. Choose optional zone interpretation.
3. Select zone.
4. Read WMS aisles across all storage types in the zone.
5. Select the aisle to build (lowest aisle remains the initial default).
6. Build the aisle module from every bin in that aisle.
7. Review post-build storage-type composition, bin counts, positions and levels.
8. Assign physical rack/storage profiles to each storage type found in the aisle.
9. Place the aisle module on the drawing.
10. Generate bin geometry/access points and hand off to Designer.

## Designer handoff
Storage profiles are resolved only when rack faces are materialized. Each rack-face/storage-type segment receives its own profile while all segments continue to reference the same independent `physical_aisle_id` when served by the same aisle.

## Operational constraint
The correction does not change aisle traffic semantics: each physical aisle remains an independent DES resource. Mixed storage types inside an aisle do not create separate aisle locks.
