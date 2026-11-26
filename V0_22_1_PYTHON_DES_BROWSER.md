# v0.22.1 — Python DES Browser Visualization

This release keeps synthetic demand and adds a browser viewer for the authoritative Python DES core.

- `/api/v022/synthetic-run` runs the Python DES and returns its event trace.
- `/python-des` visualizes that trace.
- Browser interpolates travel between Python `TRAVEL_START` and `TRAVEL_END` timestamps.
- Browser does not dispatch work, calculate activity time, seize/release aisles, or complete tasks.
- Synthetic demo has six tasks, three picker+forklift bundles, and repeated W07/W06 demand to expose contention when it occurs.

Run:

    python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000

Open:

    http://127.0.0.1:8000/python-des
