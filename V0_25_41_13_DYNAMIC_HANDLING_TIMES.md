# v0.25.41.13 — Dynamic Handling Times

Adds runtime-configurable operational service times without changing the warehouse layout/travel graph.

Supply Configuration now includes:
- Default pick time per stop (seconds)
- Pick time by bin level L1–L10 (seconds)
- Drop time per completed task (seconds)

DES behavior:
- On arrival at a rack access point, the synthetic logical-bin level is selected deterministically from the reachable bin catalog using the scenario seed.
- The configured level-specific pick time becomes actual DES dwell time and is emitted on PICK_START/PICK_COMPLETE.
- After return to Pack/Drop, configured drop time becomes actual DES dwell time and is emitted as DROP_START/DROP_COMPLETE.
- Forklift state displays PICKING and DROPPING during these service activities.

These parameters are stored in the simulation package supply configuration and are applied when the DES session is rebuilt.
