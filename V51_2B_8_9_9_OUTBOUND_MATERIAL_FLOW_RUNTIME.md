# v51.2B.8.9.9 — Outbound Material Flow Runtime Restoration

## Problem
The Designer warehouse-process selector was being validated and saved, but the live DES still executed the older `pick -> single drop -> task complete` path. As a result, picked material was not visibly progressing through consolidation/packing, shipping staging, and loading.

## Fix
- Compile selected outbound process steps into an executable `material_flow` pipeline.
- Preserve operational-zone input/output modes in the travel graph.
- After the picker/forklift drops the picked load, create an independent material/load entity.
- Material entity emits movement and stage-processing DES events through the selected operational zones.
- Forklift/resource becomes available after drop; material flow continues independently.
- Live Simulation renders material/load markers separately from resources.
- Orders Completed increments on `ORDER_COMPLETE` at the end of material flow, not on `ORDER_PICK_COMPLETE`.
- Terminating Loading/Shipping zones complete the material/order flow while the handling resource remains reusable.

## Runtime event sequence
Typical outbound flow:

`PICK_COMPLETE -> DROP_COMPLETE -> MATERIAL_CREATED -> MATERIAL_MOVE_BEGIN/END -> MATERIAL_STAGE_START/COMPLETE (Consolidation) -> ... Shipping Staging -> Loading -> MATERIAL_COMPLETE -> ORDER_COMPLETE`

## Validation
Full regression suite: 257 passed.
