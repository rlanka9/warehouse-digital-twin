# v51.2B.8.9.34 — Geometry-Aware Connector Extension

This version adds a third topology-normalization pass for residual rack-serving components that remain beyond the standard 10 ft proximity tolerance.

## Behavior

- Standard topology normalization remains at 10 ft.
- Residual component auto-extension is considered only between 10 ft and 30 ft.
- The source must be an endpoint of a forklift-capable aisle/spatial path.
- The proposed connection must align with the aisle endpoint's outward direction (`cos >= 0.70`).
- The target must belong to the primary forklift component and a non-aisle forklift path.
- Wall and explicit no-connect crossings block the extension.
- Competing targets within 20% distance and similar alignment are treated as ambiguous and are not auto-connected.
- Accepted compiler extensions are bidirectional graph-level topology edges; warehouse geometry and WMS bin identity are not moved or rewritten.

## Audit

The travel graph now records:
- `geometry_extension_count`
- `geometry_extension_max_ft`
- `geometry_aware_extended`
- `alignment_cos`

Validate Layout also reports geometry extension count.

## Validation

322/322 regression tests passing.
