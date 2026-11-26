# PA2 Omniverse Runtime — v0.10.0

This milestone moves beyond static USDA inspection.

## Runtime ownership

Warehouse Simulation Studio remains authoritative for:
- orders and tasks
- release/wave logic
- picker assignment
- dispatch
- routing
- simulation clock
- KPIs and cost

Omniverse/Kit renders the state.

## One end-to-end flow

`Order -> Pick Task -> Picker -> multi-stop route -> Pick -> Pack/Stage`

The browser controls Run/Pause/Step/speed. The Omniverse runtime polls the current
live session and moves picker capsules/routes in the calibrated PA2 stage.

## Setup

1. Generate `exports/PA2_Warehouse.usda`.
2. Start Studio:
   `python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000`
3. Open Studio and start a PA2 Live Simulation.
4. Open `exports/PA2_Warehouse.usda` in an Omniverse/Kit application with Script Editor.
5. Run `omniverse_pa2_runtime.py` in Script Editor.

The runtime creates:
- `/Warehouse/Cameras/Overview`
- `/Warehouse/Lights/Sun`
- `/Warehouse/Lights/Fill`
- `/Warehouse/Actors/*`
- `/Warehouse/Routes/*`

It automatically selects the overview camera when the Kit viewport utility is available.

## Coordinate contract

Warehouse spatial model `(X, Y, height)` maps to OpenUSD `(X, height, Y)`.
Static geometry, picker positions and route curves all use this same contract.

## Fidelity

`CALIBRATED_SCHEMATIC` means the topology/relative placement is calibrated from
the PA2 floor-plan reference but is not yet dimensionally verified CAD geometry.
