# v51.2B.8.9.59 — Warehouse Orchestrator + Resource Executor Architecture

This build formalizes the runtime into three layers:

1. **Warehouse Orchestrator** — owns released WMS jobs, priority/dispatch, resource selection, complete-job assignment, job lifecycle, and exception records.
2. **Resource Executor** — a forklift/picker/AMR executes exactly one assigned job to a terminal state and never pulls directly from the global task queue.
3. **Physical Rules / Traffic Manager** — governs whether requested movement is physically allowed: graph routing, aisle ownership, aisle-mouth waiting, canonical segment reservation, junction reservation, speed/motion profile, and pick/drop dwell.

## Invariants
- Only the orchestrator may transition a job from QUEUED to ASSIGNED.
- A resource owns at most one orchestration job at a time.
- Job ownership persists through travel, traffic waits, aisle waits, picking, and dropping.
- A resource becomes available only after the job reaches COMPLETE or FAILED.
- Physical blocking changes execution state but does not return the job to the dispatch queue.

## New runtime events
- `ORCHESTRATOR_JOB_QUEUED`
- `ORCHESTRATOR_JOB_ASSIGNED`
- `ORCHESTRATOR_JOB_COMPLETE`
- `ORCHESTRATOR_JOB_FAILED`
- `ORCHESTRATOR_RESOURCE_AVAILABLE`
- `RESOURCE_EXECUTION_STATE`

The live simulation includes a Warehouse Orchestrator card with queued, active, complete, failed, and available-resource counts.
