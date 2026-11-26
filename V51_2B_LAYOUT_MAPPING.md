# v51.2B — AI-Assisted Layout Mapping

## Purpose
v51.2B bridges WMS bin identity to physical Designer geometry when SAP/WMS coordinates are missing or only contain placeholder zeros.

## Input
1. Spatial Master draft produced by v51.2A from LAGP-like bin master data.
2. Warehouse layout drawing / Designer background.
3. A small set of user- or AI-proposed service-aisle anchors.

## Anchor model
Each anchor is a directed service-aisle centerline with a start/end point. One or two inferred WMS storage structures can bind to the same centerline as LEFT/RIGHT rack faces. This lets a handful of anchors generate coordinates for thousands of bins.

## Generated mapping
For each mapped WMS location the product stores three separate concepts:
- WMS identity and logical structure (warehouse, storage type, bin, aisle, position, level/slot candidate)
- physical geometry (x/y on rack face, z from configured level spacing)
- operational access (x/y on aisle centerline, stable access-node ID)

`travel_edge_id` is intentionally left unresolved in v51.2B. v51.2C will snap access points to the authoritative Designer travel network and validate/publish the Spatial Master.

## SAP zero coordinates
SAP WM often exports unmaintained LAGP X/Y/Z as 0/0/0. v51.2A/B now detects an all-zero X/Y population and treats it as missing geometry rather than placing all bins at the origin.

## PA2 R-zone validation
Using the provided `LAGP_R_complete.XLSX` extract:
- 4,210 location rows read
- 4,191 logical locations structurally inferred
- 0 locations with maintained X/Y after zero-placeholder handling
- 10 candidate structures detected
- 19 exception/review rows

The supplied `config/spatial/pa2_r_layout_anchor_template.json` is a convenience template only. It contains no invented physical coordinates.
