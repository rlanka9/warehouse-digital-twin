# v0.25.7 — Generic Graph-Driven DES

- Compiles the active Warehouse Layout Designer travel graph into the Python DES physical-network schema.
- Removes PA2 hard-coded routing from the new Network Simulation workflow.
- Preserves directed edges, distance, capacity, speed limit, and allowed travel modes.
- Maps designer WALK/CART to picker travel; forklift/AMR/AGV/conveyor remain distinct modes.
- Builds demand and picker supply from the active warehouse package.
- Adds `/network-simulation` and `/api/designer/runtime/run`.
- Each warehouse can therefore apply its own layout + graph + demand + supply to the same Python DES runtime.

## Current boundary
The generic run uses graph nodes as synthetic pick destinations. Semantic station/bin assignment is the next layer: bind Receiving, Pick, Pack, Ship, bins/racks and resource home locations to graph nodes so operational processes can be authored without PA2-specific names.
