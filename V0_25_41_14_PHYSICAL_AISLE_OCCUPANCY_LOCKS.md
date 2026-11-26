# v0.25.41.14 — Physical Aisle Occupancy Locks

- Controlled aisles are authoritative DES resources (capacity from Layout Designer, normally 1).
- Explicit graph edge_ids are used when present. Older controls with empty edge_ids recover edge membership geometrically from the control rectangle.
- A forklift acquires the aisle at entry and retains the lease across travel and PICK dwell.
- The aisle is released only when the forklift route crosses back out of the physical aisle.
- A second forklift waits at the aisle boundary instead of entering.
- Events: CONTROL_AISLE_REQUEST, CONTROL_AISLE_WAIT, CONTROL_AISLE_ENTER, CONTROL_AISLE_EXIT.
- Live resource state exposes WAITING FOR AISLE.
- Blocked Time now includes controlled-aisle and edge waiting.
