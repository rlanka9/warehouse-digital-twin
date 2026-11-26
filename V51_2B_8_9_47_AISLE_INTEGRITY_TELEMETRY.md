# v51.2B.8.9.47 — Aisle Constraint Integrity Telemetry

Adds independent evidence that capacity-controlled aisles obey their configured occupancy limits during a full DES run.

## Event telemetry
The DES retains CONTROL_AISLE_REQUEST, CONTROL_AISLE_WAIT, CONTROL_AISLE_ENTER and CONTROL_AISLE_EXIT events even in summary logging mode.

## Independent validator
Run analytics reconstructs aisle occupancy from the event timeline rather than trusting the live TrafficManager occupancy counter. For every controlled aisle it derives:

- entries and lock requests
- wait events, total/average/P95/max wait
- peak simultaneous occupancy
- occupancy minutes and longest occupancy interval
- occupancy violation count and violating workers/time

Run status is PASS only when controlled aisles were exercised and reconstructed occupancy never exceeded configured capacity. Runs with configured aisles but no entries are NOT_EXERCISED; layouts without controlled aisles are NOT_CONFIGURED.

## Analytics
The Analytics page adds an Aisle Constraint Integrity section with the run verdict, max simultaneous occupancy, violation count, congestion/wait statistics, and per-aisle detail.

## Runs comparison
Persisted run analytics includes aisle integrity. The Runs page exposes aisle waits and occupancy violations and lets those metrics participate in scenario comparisons.

## Validation
350 regression tests pass, including independent replay tests that detect an intentionally overlapping two-forklift aisle event sequence.
