# v51.2B.6 — Parametric Aisle Module Builder

## Purpose
Turn WMS-derived aisle composition into a placeable rack/aisle module before creating Designer geometry.

## Flow
1. Digest WMS bin master.
2. Select optional Zone and Storage Type.
3. Save/confirm Rack / Storage Profile.
4. Build aisle modules from actual WMS aisle, bay/position, level and bin identities.
5. Preview the selected module in lightweight 3D.
6. Place the module in the warehouse drawing using two service-aisle points.
7. Generate bin geometry and independent aisle access semantics.
8. Send mapped racks/aisles/bins to Designer.

## Aisle Module
Each module contains:
- physical aisle identity
- one or two serving rack faces
- WMS aisle identities per face
- actual WMS position values
- actual WMS level values
- original WMS bin IDs
- rack/storage profile
- length, height, rack depth and aisle width
- service mode
- capacity=1 / passing_allowed=false defaults

No WMS bin identities are fabricated.

## Placement
The user selects a module and clicks the START and END of its physical service aisle in the drawing. The module's selectors are converted into the standard Spatial Master layout anchor, so all previous layout mapping and Designer handoff behavior remains compatible.

## Operational rule
A module is an authoring object. Its physical aisle remains an independent DES resource. Neighboring aisle modules can operate concurrently.
