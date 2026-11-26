# v0.16.1 — 3-minute stall fix
The horizon was not the real cause. The actor movement state machine could stall on repeated/zero-length topology waypoints after several minutes.
This release safely consumes movement across segments, skips zero-length joins, explicitly releases aisle/connector locks, and adds a visible simulation clock plus stall watchdog.
Default horizon remains 8 hours with continuous demand.
