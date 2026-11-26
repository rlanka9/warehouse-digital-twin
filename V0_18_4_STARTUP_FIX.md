# v0.18.4 — Startup Fix
v0.18.3's watchdog referenced `simTime`, which does not exist in the lane showcase.
The real simulation clock is `sim`. This caused a ReferenceError on the first Run tick.
The watchdog now uses `sim`. Picking/drop dwell behavior remains unchanged.
