# v0.25.18 — Simplified Aisle Mouths

- Replaces normal aisle-to-trunk connector objects with direct T-junction aisle mouths.
- `Connect Aisle Mouth to Trunk…` extends the selected aisle endpoint directly to a compatible trunk and inserts a real trunk junction.
- `Generate Aisle Mouths on Selected Trunk` batch-connects compatible nearby aisle endpoints without creating separate connector paths.
- Adds semantic `aisle_mouths` metadata for DES/topology use.
- Controlled-aisle capacity remains independent from trunk capacity; the aisle lock applies only to controlled edges.
- Reduces unselected endpoint/intersection marker sizes; larger editing handles appear on selection.
- Existing v0.25.17 project files remain loadable; legacy auto-connector paths are preserved rather than destructively migrated.
