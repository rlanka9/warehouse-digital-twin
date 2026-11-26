# v0.9.3 — Omniverse coordinate convention

Warehouse spatial model:
- X = warehouse horizontal axis
- Y = warehouse depth axis
- Z = physical height

OpenUSD / Omniverse:
- USD X = warehouse X
- USD Y = warehouse Z / height
- USD Z = warehouse Y

Example: warehouse `(420, 250, 0)` becomes USD `(420, 0, 250)`.

The same conversion is applied to the floor, zones, racks, service areas,
live picker actors, and live route curves.

Fidelity remains `CALIBRATED_SCHEMATIC`.
