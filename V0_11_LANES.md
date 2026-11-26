# v0.11 — Lane-Based Warehouse Simulation

Run:
`python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000`

Open:
`http://127.0.0.1:8000/lane-showcase`

Movement contract:
`BIN -> PICK FACE -> LANE -> INTERSECTION -> LANE -> PICK FACE -> BIN`

Lanes have width, speed, direction, capacity and occupancy. Routing cost reacts to congestion.
The included PA2 geometry is CALIBRATED_SCHEMATIC pending physical lane validation.
