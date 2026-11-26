# v0.25.41.9

- Forklift fleet count remains configurable in Supply Attributes.
- Added forklift base speed (ft/s), efficiency factor, and operating cost/hour.
- Effective DES forklift speed = base speed × efficiency.
- Backward-compatible defaults: 6 ft/s, efficiency 1.0, cost 0.
- Live forklift marker now displays current DES task ID and activity below the forklift ID.
- Resource panel remains synchronized with the same DES task state.
- Immutable travel-leg playback from v0.25.41.8 is preserved.
