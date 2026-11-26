# v0.25.11 Fine-Grained Object Delete

Adds individual deletion/edit controls to Warehouse Layout Designer.

## Selection and deletion
- Whole travel path: select path and Delete.
- Waypoint: select yellow waypoint and Delete; neighboring segments reconnect. If the path only has two points, deleting a waypoint removes the path.
- Path segment: click the segment while its path is selected, then Delete. The path is split into two disconnected paths where possible.
- Station connector: click the connector and Delete without deleting station/path.
- Rack auto-access point: click the generated access point and Delete to disable it. Disabled access is persisted by rack bay/side and excluded from the generated DES graph; it is not silently regenerated.
- Rack, zone, wall, station and whole path deletion remain supported.

The Properties panel identifies the selected sub-object and changes the Delete button label accordingly. All deletion operations participate in Undo/Redo history.
