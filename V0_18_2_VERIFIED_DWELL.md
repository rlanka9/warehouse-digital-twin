# v0.18.2 — Verified Pick/Drop Dwell

Fixes the pick-service trigger so it is tied to arrival at the calculated bin-depth point,
rather than inferred from the next route segment.

State sequence:
TO_BIN -> PICKING AT BIN -> FROM_BIN -> DROPPING AT PACK -> next assignment / RETURN_HOME.

The live task label shows remaining service time, e.g.
Picking · W074505 · 31s
Dropping · Pack · 14s

The resource remains stationary while activityRemaining is consumed from simulation time.
