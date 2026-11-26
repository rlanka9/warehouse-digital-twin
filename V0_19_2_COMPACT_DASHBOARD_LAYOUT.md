# v0.19.2 — Compact Mixed Dashboard Layout

The previous fix prevented the warehouse card itself from stretching, but CSS Grid still
made the entire top row as tall as the right sidebar. The separate `.bottom` row therefore
still had to wait for the right column to finish.

v0.19.2 changes the page composition:
- Left column: warehouse canvas, then Legend / Picker Queue / Lane Utilization / Throughput.
- Right column: Key Metrics / Event Stream / Selected Entity / Resource Task Monitor.
- Both columns flow independently, so a tall right sidebar no longer creates blank space
  underneath the warehouse.
- Responsive layouts collapse to 2 columns and then 1 column on narrower screens.

No DES, demand, resource, timing, routing, or queue behavior changed.
