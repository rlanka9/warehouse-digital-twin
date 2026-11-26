# v0.12 PA2 Operational Lane Model

PA2 rules now represented:
- E00-E08 (9 aisles)
- W01-W13 (13 aisles)
- P01-P09 (9 aisles)
- R01-R08 (8 aisles)
- 39 storage aisles total
- no passing inside storage aisles
- no opposing entry while occupied
- two opposing directional lanes on main corridors
- pickers and forklifts share main corridors
- Receiving, Pack and Ship are explicit operational concepts

Run:
python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000

Animation:
http://127.0.0.1:8000/lane-showcase

Topology:
http://127.0.0.1:8000/pa2-operational

Fidelity: CALIBRATED_SCHEMATIC until lane dimensions and exact aisle access points are field validated.
