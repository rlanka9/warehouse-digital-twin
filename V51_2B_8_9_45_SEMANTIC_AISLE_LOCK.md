# v51.2B.8.9.45 — Semantic physical-aisle occupancy lock

## Problem
Two forklifts could appear in the same capacity-1 physical aisle because controlled-edge membership depended primarily on whether each compiled edge midpoint fell inside a Designer control rectangle. Split edges, rack-access spurs, overlapping controls, or imperfect control geometry could therefore leave segments unlocked or assigned inconsistently.

## Fix
- Preserve `physical_aisle_id` on compiled Designer path edges and rack-access spur edges.
- Bind traffic-control membership by matching `traffic_control.physical_aisle_id` to `edge.physical_aisle_id` first.
- Preserve `physical_aisle_id` into the Python `Edge` model.
- Use rectangle/midpoint matching only as a legacy fallback for layouts that do not yet carry semantic aisle identity.
- Capacity remains defined by the controlled aisle (normally 1).
- The Python runtime retains the aisle lease through rack pick dwell and releases it only after crossing out of that aisle on the next travel leg.

## Validation
Regression verifies two simultaneous forklift requests for the same capacity-1 aisle: forklift 2 enters only after forklift 1 exits. Full suite: 344 passed.
