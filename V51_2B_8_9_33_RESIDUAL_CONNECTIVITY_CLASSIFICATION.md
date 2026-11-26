# v51.2B.8.9.33 — Residual Connectivity Classification & Component Normalization

## Purpose
Extend topology normalization beyond aisle-mouth near misses so disconnected rack-serving components can be safely joined to the primary forklift network when the compiled graph itself proves they are within the configured safe tolerance.

## Changes
- Added component-level forklift graph normalization after rack-access nodes are compiled.
- Auto-joins only to nodes belonging to a non-aisle forklift path in the primary rack-serving component.
- Preserves the 10 ft safe tolerance.
- Respects wall barriers and explicit no-connect markers.
- Does not auto-connect aisle-to-aisle simply because they are close.
- Adds residual connectivity classification:
  - INDIRECT_CROSS_PATH_TOPOLOGY
  - GAP_BEYOND_TOLERANCE
  - BLOCKED_OR_NO_CONNECT
  - TRUE_MISSING_CONNECTION
  - DIRECTION_ONLY_REACHABILITY
- Exports residual connectivity audit in the travel graph.
- Validate Layout now reports residual component and direction-only counts.

## Validation
316/316 regression tests passing.
