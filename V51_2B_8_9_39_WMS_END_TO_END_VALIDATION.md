# v51.2B.8.9.39 — WMS End-to-End Validation

This release closes the WMS execution traceability loop validated from a clean server state.

Validated chain:
1. Apply executable warehouse runtime.
2. Import `warehouse-real-workload-v1` workload.
3. Validate 100% WMS network executability.
4. Compile real WMS rows into historical-release DES orders.
5. Release transfer orders at imported historical release times.
6. Create discrete-order tasks with WMS lines represented as pick stops.
7. Assign forklifts and route on the physical network.
8. Complete pick/drop/order lifecycle and KPIs.
9. Reconstruct WMS row lifecycle from the authoritative active DES session.

Fixes:
- Initialize `ACTIVE_LIVE_SESSION_ID` at server startup so workload inspection before Run is safe.
- Store applied warehouse identity on Designer live sessions only; preserve compatibility of generic `/api/live/start`.
- WMS workload endpoint now reports live `des_status`, `assigned_resource`, and `des_task_id` by TO/order lifecycle.
- Browser workload viewer falls back to authoritative server lifecycle state when browser-local replay events are unavailable.

Validation:
- Full regression suite: 333/333 passed.
- Representative historical-release integration: 3 WMS rows / 2 TOs / 2 DES tasks completed with correct release timing.
- Stress validation: 2,069 WMS rows -> 690 TO/order tasks, 100% executable, 690 completed, 2,069 viewer rows completed, 30,351 DES events.
