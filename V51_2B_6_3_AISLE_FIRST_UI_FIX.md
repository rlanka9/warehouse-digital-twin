# v51.2B.6.3 — Aisle-First UI Correction

This release corrects the Spatial Master UI to match the aisle-first mixed-storage architecture.

## Recommended hierarchy
Zone (optional) → WMS Aisle → Position → Level → Bin.

Storage Type is not a build-time hierarchy dimension. It is shown only after an aisle is built as storage composition metadata and can then receive rack/storage profiles.

## UI corrections
- Selectable Hierarchy aggregates aisle content across all storage types.
- Aisles are shown directly under Zone and sorted numerically.
- Storage Type appears as composition metadata under an aisle, not as a required selection.
- Fixed the Parametric 3D Aisle Builder panel being nested inside the hidden legacy multi-aisle panel.
- Recommended module mode now visibly exposes Zone, Read Aisles from WMS, WMS aisle selector, 3D preview, post-build storage composition, profile assignment, and 2-point placement.

Legacy multi-aisle and single-rack-face modes remain available for exceptions, but are not the recommended workflow.
