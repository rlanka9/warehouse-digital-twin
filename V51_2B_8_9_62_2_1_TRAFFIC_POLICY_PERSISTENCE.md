# v51.2B.8.9.62.2.1 — Traffic policy persistence

Root cause: the Save Traffic Policy button binding was inline inside a script with a src attribute. HTML browsers ignore that inline body. The binding now runs in the main executable inline script before Designer boot. The handler captures and validates numeric inputs before snapshotting, preserves explicit zero, invalidates the graph cache, persists the model and refreshes the summary (including approach speed).

Validation: 396 tests passed (394 existing, 2 new). The Chromium test executes actual Designer HTML, clicks Save Traffic Policy, checks summary and serialized draft, captures real project export JSON, imports it through the real file-input handler, applies the layout using the real graph compiler and sends the captured package through FastAPI TestClient to the live DES endpoints. It verifies 2 m / 2 sec / 2 mph, a compiled STOP point, and actual stop and headway events. Browser storage/download and network transport are substituted because sandbox browser navigation is blocked. This test uses a small connected warehouse, not the customer PA2 project. Right-of-way remains metadata. No parking changes.

JavaScript syntax checks passed for Designer and Simulation.
