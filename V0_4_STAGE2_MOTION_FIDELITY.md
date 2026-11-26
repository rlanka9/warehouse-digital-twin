# v0.4 — Stage 2 Motion Fidelity

This release upgrades the physical-network DES from constant `distance / speed` travel to configurable warehouse vehicle motion while preserving the existing traffic graph, aisle locks, edge occupancy events, and playback model.

## Implemented

- **Physical motion runs**: consecutive straight graph edges are compiled into one run for timing. Geometry nodes no longer create artificial full-speed stops.
- **Acceleration / deceleration**: trapezoidal or triangular velocity profiles with configurable `accel_ft_s2` and `decel_ft_s2`.
- **Cornering**: sharp heading changes split runs and use configurable `turn_speed_ft_s` rather than stopping to zero.
- **Loaded travel**: forklift travel after the first pick uses `forklift_loaded_speed_factor`.
- **Vertical mast motion**: forklift pick service can be computed from bin level height, lift speed, lower speed, and fork-cycle seconds.
- **Edge resources preserved**: timing is calculated at run level but prorated to original edges, so aisle controls and edge occupancy continue to work.
- **Simulation UI controls**: acceleration, deceleration, turn speed, loaded-speed factor, bin-level height, mast lift speed, and mast lower speed are editable in Supply Configuration.

## Default preliminary parameters

These defaults are placeholders for calibration, not claimed site measurements:

- acceleration: `2.0 ft/s²`
- deceleration: `2.5 ft/s²`
- turn speed: `2.5 ft/s`
- loaded speed factor: `0.8`
- bin level height: `3.0 ft`
- mast lift speed: `1.0 ft/s`
- mast lower speed: `1.2 ft/s`
- fork cycle: `6 sec`

They should be replaced with actual warehouse observations/equipment specifications during Stage 3 calibration.

## Runtime-contraction design

The authoritative physical graph is **not destructively contracted**. Instead, the motion planner contracts compatible straight edge chains into timing runs while retaining every original edge for resource constraints and visualization. This avoids accidentally deleting aisle boundaries, intersections, or capacity controls.

## Validation

- Motion unit/integration tests added.
- Existing physical aisle-lock tests pass.
- Full suite: **198 passed**.
