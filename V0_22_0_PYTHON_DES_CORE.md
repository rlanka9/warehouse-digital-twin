# v0.22.0 — Python DES Core

This milestone establishes the Python simulation authority without replacing the stable browser showcase yet.

## Authoritative vertical slice
Task release → Python queue → dispatch → persistent picker+forklift bundle → physical travel → exclusive aisle seize/wait → pick dwell → aisle release → Pack travel → drop dwell → complete.

## Boundary
Python owns simulation time, operational decisions, locks, state transitions, events and KPIs. A future browser adapter will interpolate/display Python travel activities; it must not make warehouse decisions.

## New package
`warehouse_sim/` contains domain models, event store, routing contract, dispatch strategies, picking service calculation, and `PythonWarehouseSimulation`.

## Deliberately deferred
PA2 July historical adapter, browser API cutover, interruptible return-to-home, full PA2 graph router integration, and replacement of the v0.21 analytical Experiment Runner. These should be migrated after the core vertical slice is validated.

## Smoke run
`python run_v022_python_core.py`

## Tests
`python -m pytest -q`
