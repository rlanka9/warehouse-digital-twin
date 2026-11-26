# v0.18.3 — Dwell Runtime Fix
Fixes the state transition introduced with explicit pick/drop dwell.
Pick timer completion now resumes FROM_BIN travel.
Pack timer completion now enters AT_PACK and normal dispatch/return logic.
A 120-simulated-second per-resource watchdog prevents a stale resource/aisle lock from deadlocking the shift.
