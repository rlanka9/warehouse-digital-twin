# v0.13.1 — PA2 Bottom-Lane Correction

Correction based on PA2 operations feedback:

- Removed the bottom horizontal warehouse edge from the picker/forklift travel network.
- Removed its directional arrows and intersection nodes from the animation.
- Removed `SOUTH_MAIN` from the operational traffic model.
- P-zone access now uses the center vertical corridor.
- R-zone access now uses the east vertical corridor.
- P/R traffic returns to the valid middle east-west corridor before traveling toward Pack.
- Receiving remains an explicit operational zone but the bottom boundary is not treated as a picking lane.

Fidelity remains CALIBRATED_SCHEMATIC pending exact physical lane/access-point validation.

Run:
`python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000`

Open:
`http://127.0.0.1:8000/lane-showcase`
