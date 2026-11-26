# v0.25.15 Controlled Aisle Locks

Adds Controlled Aisle / Traffic Zone objects for narrow warehouse aisles.

- Draw a control zone around an aisle.
- Shared capacity applies to all compatible travel edges inside the zone.
- Default mode: Forklift; default capacity: 1.
- Configurable mode, capacity, direction metadata, FIFO/Priority metadata, clearance time, enabled state.
- Canvas badge shows shared capacity.
- Graph schema v1.4 exports `traffic_controls` and annotates affected edges with `control_group`, `control_capacity`, and `control_clearance_s`.
- Python physical runtime creates a shared Resource per control group. A vehicle acquires the aisle lock before the first controlled edge and keeps it across contiguous controlled edges until it exits; clearance time can delay release. This prevents two forklifts from occupying different segments of the same capacity-1 aisle simultaneously.
- Existing projects are hydrated with an empty `traffic_controls` collection.

Validation: JavaScript syntax check, Python compile, 170 regression tests.
