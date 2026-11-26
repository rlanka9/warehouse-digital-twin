# v0.25.5 Smart Network Authoring

Built on v0.25.4 Warehouse Layout Designer.

## Added
- Smart snapping while drawing travel paths to existing path endpoints/waypoints, path segments, stations, rack corners, and grid.
- When a new path snaps to the middle of an existing path, a real waypoint is inserted into the existing path so graph topology matches the visual connection.
- Station connectors now insert a waypoint into the target travel path.
- Endpoint markers for travel paths.
- Repeated directional arrows along every segment of one-way paths, including reverse-direction paths.
- Physical connectivity analysis using weak network components.
- Disconnected network sections are visually dashed and validation reports the number of disconnected sections.
- Validation also reports one-way directed edges and stations that are not yet connected to the travel network.

## Intent
This release makes the user-authored geometry authoritative for DES routing. A visually snapped connection is represented as a graph connection rather than merely overlapping SVG geometry.
