# v0.23.2 — Synthetic Demand + Queue Visibility

- Python DES remains authoritative.
- Synthetic task generation now spans all modeled PA2 E/W/P/R aisles rather than a five-bin test catalog.
- Configurable synthetic zone mix (default E20/W40/P25/R15).
- Waveless fixed/randomized and wave release patterns are passed to Python.
- Manual task injection supports zone, aisle, column, level, quantity at the current simulation time.
- Manual injection deterministically rebuilds the Python event schedule and resumes the browser at the same simulation time; it is not a second JavaScript simulation engine.
- Unassigned task queue shows task, bin, and current queue wait.
- Aisle queue status shows the resource inside each active aisle and resources waiting for that aisle.
- Existing v0.23.1 physical routing and speed semantics are preserved.
