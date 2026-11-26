# v0.8.0 Live Simulation — Warehouse Route Network

The browser animation remains a projection of the Python discrete-event simulation. v0.8.0 adds a derived walkable geometry layer.

## Flow

```text
Physical graph + bin metadata
        |
        v
Derived aisle centerlines
        |
        +--> bin access points
        +--> inferred cross-aisles
        +--> shipping anchor
        |
        v
Current leg + complete pick tour
        |
        v
Live browser animation
```

## Display semantics

- rack bands: gray parallel lines around the aisle centerline
- aisle centerline: dashed gray line
- planned tour: dashed route
- active leg: solid route
- picker: moving dot
- square anchor: SHIPPING / logical dispatch-stage anchor

## Fidelity

`DERIVED` means aisle geometry was inferred from available WMS/physical-twin coordinates. The physical graph remains authoritative for DES timing and KPIs. A future VERIFIED mode should ingest floor-plan/CAD geometry and explicit cross-aisles/intersections.

## v0.8.1 PA2 floor-layout layer
The live canvas now renders a derived warehouse floor underneath the DES state: zone footprints, rack bands, aisle corridors, inferred cross-aisles, receiving/GR staging, and shipping/staging. Geometry remains DERIVED until floor-plan/CAD validation; the DES/routing graph remains authoritative.

## v0.9.3 floor-geometry contract

`live_snapshot()` now carries:

- `floor_geometry_status` (`LOADED` or `FALLBACK`)
- `floor_geometry_counts`
- `floor_geometry_bounds`
- `warehouse_layout`

Floor bounds are calculated from derived aisle/service/anchor geometry and are independent of worker positions. This ensures a PA2 warehouse floor can render before the first DES event and while all workers are idle at the dispatch anchor.
