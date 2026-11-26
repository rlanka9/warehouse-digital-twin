# v51.2B.8.6 — Background Layout Handoff

Fixes Spatial Master → Designer compilation so the source warehouse drawing is embedded in the native Designer project.

## Behavior
- Spatial Master stores the selected drawing as `{name, data_url}` after upload.
- Build/Open Designer Project sends the background with canvas dimensions to the compiler.
- Download Designer Project File embeds the same background in `warehouse.layout.background`.
- Designer's existing `hydrateBackground()` displays it automatically on load.
- Geometry remains in the same drawing pixel coordinate space, so imported racks/aisles overlay the source drawing.

## Validation
- Added regression coverage for background preservation.
- Full suite: 234 tests passing.
