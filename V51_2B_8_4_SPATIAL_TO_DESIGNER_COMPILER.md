# v51.2B.8.4 — Spatial → Designer Compiler

## Purpose
Spatial Master is an upstream canonical WMS/spatial artifact, not a third Designer layout format. This revision compiles it into Designer's native `warehouse-simulation-project-v1` schema.

## Product flow
WMS + spatial rules + layout evidence → Spatial Master → Spatial→Designer Compiler → Designer Project → complete authoritative travel network → Validate → DES.

## New behavior
- Spatial Master action: **Build / Open Designer Project**.
- Spatial Master action: **Download Designer Project File** (`*.warehouse.json`).
- Generated project loads through the same native Designer project schema as a manually saved Designer project.
- Compiles mapped physical aisles to Designer aisle paths.
- Compiles one controlled-aisle resource per physical aisle.
- Compiles WMS rack faces, actual WMS bins, and known access points.
- Preserves WMS-managed sparse bins; Designer does not materialize fake rectangular bin combinations for these racks.
- Adds provenance (`managed_by: SPATIAL_MASTER`) to imported objects.
- Does **not** invent main/cross travel paths, stations, operational zones, connectors, or process topology.
- Marks project network status `AISLE_NETWORK_ONLY`; Designer remains responsible for authoritative network completion and validation.

## Validation with PADC export
Using `spatial_master_v51_2B_8.json`:
- 9 physical aisle paths
- 9 controlled aisle resources
- 27 rack faces
- 6,371 actual WMS bins
- 1,004 bay-level rack access points

The resulting project is a normal portable Designer project file.
