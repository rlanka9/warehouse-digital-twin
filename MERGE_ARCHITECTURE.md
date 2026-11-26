# Unified Warehouse Digital Twin — Merge Architecture v0.1

## Direction
Warehouse Simulation Studio is the product shell and authoritative live DES/runtime.
PADC Warehouse Replay is integrated as the SAP WM ingestion, historical replay, canonical-state, analytics, slotting, and what-if capability layer.

## Package boundaries
- `warehouse_des/` — authoritative Studio DES/runtime, process designer, travel network, physical traffic and live simulation.
- `studio/` — unified FastAPI application and browser Studio.
- `padc_app/` — namespaced PADC SAP adapters, canonical models, replay, analytics, optimization, dashboards and scenario logic.
- `padc_steps/` — namespaced staged PADC data pipeline.
- `padc_replay_des/` — legacy PADC replay DES retained only for compatibility during migration. New product features should use `warehouse_des/`.
- `config/padc/` — PADC extraction/replay/optimization configuration.
- `padc_tools/` — legacy command-line entry points and scenario samples.

## Migration rule
Do not merge the two historical `warehouse_des` packages file-by-file. They implement different event/resource semantics. Migrate PADC algorithms behind adapters into the Studio runtime incrementally.

## Target product layers
1. Data Foundation — SAP WM extraction, profiling, canonical state.
2. Physical Twin — bins, lanes, graph, travel network, aisle constraints.
3. Process/Replay — historical replay and process backbone.
4. Simulation — configurable demand, supply, handling times, congestion and resources.
5. Optimization — slotting, replenishment and operational what-if.
6. Decision Studio — experiments, KPI comparison, model confidence and execution recommendations.

## Initial unified routes
- `/` — Studio
- `/padc` — PADC capability hub inside the same FastAPI application
- `/api/padc/status` — workspace/artifact readiness
- Existing Studio APIs remain unchanged.
