# v0.25.21 — Select Aisle → Connect to Trunk

Dense rack layouts no longer require selecting an endpoint waypoint or tiny endpoint handle.

## Workflow
1. Select the aisle by clicking anywhere on its travel path.
2. Click **Connect Selected Aisle to Trunk…**.
3. Click anywhere on a compatible central/trunk path.
4. The designer chooses the nearest aisle endpoint automatically, projects it orthogonally onto the trunk, inserts the T-junction, and records the aisle mouth.

## Selection behavior
In normal Select/Edit mode, clicking a path segment selects the whole travel path. Fine-grained segment selection is available only while **Edit Path Points** is enabled. This prevents invisible segment hit areas from stealing normal aisle selection.

Endpoint handles remain available as an optional precise method, but are no longer required for the common aisle-to-trunk workflow.
