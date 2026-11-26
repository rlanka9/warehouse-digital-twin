# Warehouse Simulation Studio v0.8.1

## Live warehouse route view

The LIVE SIMULATION tab now displays a warehouse-like route instead of only moving dots over abstract graph coordinates.

- Rack/aisle bands are derived from bin coordinates grouped by zone + aisle.
- The solid route is the current travel leg.
- The dashed route is the complete active pick tour.
- Picker motion follows the derived aisle centerline and inferred cross-aisles.
- SHIPPING/DISPATCH/STAGE continue to resolve to the physical shipping anchor where configured.

Use **Follow active picker** at 60x first. The footer will show `DERIVED route` when the route geometry is inferred from WMS/graph metadata.

### Important

The DES still uses the configured physical graph for distance, congestion, blocking, and KPI calculations. v0.8.1 changes the route visualization layer so that it looks operationally like warehouse travel. Cross-aisles are inferred; they should be validated against the PA2 floor plan before calling this a verified physical twin.
