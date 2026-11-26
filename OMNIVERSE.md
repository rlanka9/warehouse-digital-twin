# v0.9.0 — PA2 Spatial Model + NVIDIA Omniverse/OpenUSD adapter

## What changed

v0.9.0 stops treating raw LAGP-derived coordinates as the PA2 floor plan.  The
user-provided PA2 layout is represented as a **calibrated schematic spatial
model**.  SAP/WMS metadata provides operational identity (`zone / aisle / bay`)
and the spatial model provides placement.

This is deliberately **not CAD fidelity**.  Validate dimensions and doorway / cross-aisle
positions before using the stage for engineering, safety, robotics, or collision studies.

## Browser twin

When warehouse `PA2` is selected, the runtime automatically loads:

`config/spatial/pa2_spatial_model.json`

Zones E, W, P, and R are placed to match the relative arrangement in the provided
floor-plan reference. Bins are projected into the appropriate zone/aisle and by bay
position.  The DES physical graph still remains the distance/traffic authority.

## Export to OpenUSD

From the Studio root on Windows PowerShell:

```powershell
python export_pa2_omniverse.py "C:\path\to\pa2_physical.json"
```

Default output:

`exports\PA2_Warehouse.usda`

You can open the USDA in an OpenUSD/Omniverse application. The stage contains:

- warehouse floor
- E/W/P/R zone footprints
- rack bands generated from calibrated aisle placements
- receiving / pack-stage / shipping / support service areas
- semantic custom metadata (`wh:id`, `wh:kind`, `wh:label`, `wh:fidelity`)

## Architectural boundary

Python DES remains authoritative for process/task/worker decisions. Omniverse is a
renderer/digital-twin consumer.  The next adapter increment can stream worker/equipment
transforms from the existing live simulation state rather than moving simulation logic
into Omniverse.
