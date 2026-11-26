# v0.25.39.1 — Apply Runtime Fix

- Moves the executable simulation snapshot from browser localStorage to the local FastAPI server.
- Apply shows Applying…, Applied ✓, or an explicit error.
- The warehouse is marked Applied only after the server accepts the runtime snapshot.
- Network Simulation loads the authoritative applied snapshot from `/api/designer/runtime/applied`.
- No PADC layout/network changes are made.
