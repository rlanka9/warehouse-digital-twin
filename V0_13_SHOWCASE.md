# v0.13 — PA2 Warehouse Simulation Showcase

Uses the approved PA2 dashboard visual direction as the browser simulation presentation layer.

Run:
python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000

Open:
http://127.0.0.1:8000/lane-showcase

Includes animated pickers/forklifts, E/W/P/R aisles, Receiving/Pack/Ship zones,
two-direction main lanes, no-passing aisle queues, live metrics, event stream,
entity inspection, lane utilization and throughput trend.

Fidelity: CALIBRATED_SCHEMATIC pending physical/CAD validation.
