# v0.25.16 Selection-Only Canvas Labels

Dense warehouse layouts now default to a clean geometry-first canvas.

## Behavior
- Zone names appear only while the zone is selected.
- Rack name, bay/level summary, and bay access labels appear only while the rack is selected.
- Station names appear only while the station is selected.
- Transfer names and IN/OUT port legends appear only while the transfer is selected.
- Controlled-aisle capacity badge and descriptive legend appear only while the controlled aisle is selected.
- Core geometry, paths, access-point dots, transfer ports, and controlled-aisle boundaries remain visible so the network can still be understood and edited.
- Properties remain available in the right-side inspector when an object is selected.

This is intentionally a display-only cleanup; project and DES schemas are unchanged.
