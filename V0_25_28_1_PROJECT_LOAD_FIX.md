# v0.25.28.1 — Project Load Fix

Fixes the `endpointConnectMode is not defined` exception introduced in v0.25.28.

- Initializes `endpointConnectMode` with the other designer interaction state before any render/load can use it.
- Clears transient manual-connection state before binding a newly loaded project.
- Keeps the v0.25.28 three-stage Route Target Mode unchanged.
- Does not alter project schema or warehouse object collections.
