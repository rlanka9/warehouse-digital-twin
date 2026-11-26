# v51.2B.8.9.62.2 — Traffic control point authoring

Select a marker or its Objects list entry. Edit the type, coordinates (feet), enabled flag and optional per-point stop, speed and priority overrides; Apply Changes. Use Delete Control Point to remove it. Blank numeric overrides inherit warehouse defaults, while zero is explicit. New points inherit defaults. Save Traffic Policy commits warehouse defaults; Save Project File exports the layout and policies. Apply to Simulation recompiles. The policy summary refreshes after changes. Undo/redo uses layout snapshots.

Validation: 394 pytest tests passed (391 existing + 3 new); Designer and simulation inline JavaScript syntax checks passed. The authoring tests use Node with simulated form/persistence hooks; browser interaction and PA2 project round-trip have not been manually tested. Nearest-node compilation behavior and metadata-only right-of-way are unchanged. Parking and integrated connectivity validation are later phases.
