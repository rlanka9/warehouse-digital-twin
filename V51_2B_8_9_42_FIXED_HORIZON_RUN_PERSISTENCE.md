# v51.2B.8.9.42 — Fixed-Horizon Run Persistence

## Problem
Completed shift studies were only persisted when the DES event queue became empty. A valid fixed-horizon study (for example an 8-hour shift ending at 480 minutes) can intentionally retain backlog and future events, so it was visible in Analytics but absent from Runs.

## Fix
- `/api/live/advance` now accepts the selected study `horizon_min`.
- Reaching the selected horizon finalizes the study even when DES backlog remains.
- Fixed-horizon runs are persisted once with `completion_reason = HORIZON_COMPLETE`.
- Event-queue exhaustion remains `DES_COMPLETE`.
- Analytics uses the fixed study horizon as the denominator for throughput and utilization.
- Ending backlog is preserved as a result, not treated as an incomplete run.
- Duplicate polling at the horizon cannot create duplicate persisted run files.

## Validation
- Added a regression test that reaches a fixed horizon with future DES work still queued.
- Confirms the run appears in `/api/analytics/history` exactly once.
- Full regression suite: 336 passed.
