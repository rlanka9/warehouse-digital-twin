# v0.25.17 — Aisle-to-Trunk Network Connections

Adds explicit authoring tools for connecting aisle endpoints to a central/trunk travel path.

## New interactions
- Select an endpoint waypoint, choose **Connect Selected Endpoint to Path…**, then click a compatible destination path.
- Select a central/trunk path and choose **Connect Nearby Aisles to Selected Path** to batch-connect compatible aisle endpoints within a user-entered distance.
- Connections create real junction waypoints on the trunk and orthogonal connector paths where practical.
- Travel-mode compatibility is enforced; e.g. forklift aisles connect only to paths that also permit forklift.
- Auto-generated connectors remain normal graph paths and therefore participate in DES routing.
- Controlled-aisle locks remain scoped to the aisle; the connector/trunk is outside the lock unless physically covered by the control zone.
- Esc cancels endpoint-connect mode.
