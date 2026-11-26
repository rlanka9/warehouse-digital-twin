# v0.25.14 — Port-Based Network Authoring

## Purpose
Make multimodal warehouse travel/material-flow networks easier to author directly on the canvas.

## Transfer connector ports
- Every Transfer / Handoff object exposes visible IN and OUT ports.
- IN port uses the configured input mode; OUT port uses the configured output mode.
- Ports are labeled with role and mode.
- Compatible path drawing snaps to ports.
- A path may start or end on a port.
- Connected ports render filled so incomplete handoffs are easy to spot.
- Incompatible path modes are not snap targets.

## DES graph semantics
Travel graph schema is v1.3. Transfer stations compile to explicit transfer-port nodes plus the transfer operation node. Connections are explicit rather than inferred by proximity:

travel path -> IN port -> transfer operation -> OUT port -> travel path

This supports Forklift, AMR, AGV, Conveyor, Walk/Picker and Cart, including intra-mode handoffs.

## Faster authoring
- Connect Selected to Compatible Network creates short mode-compatible connectors from a selected transfer to nearby networks.
- Generate Network Suggestions creates editable aisle centerlines from rack geometry for Walk, Forklift, AMR, AGV or Cart.
- Existing smart path snapping, segment branching, rack bay access generation, automatic intersections, no-connect crossings, undo/redo and fine-grained delete remain available.

## Validation
Transfer validation uses actual port endpoint connections. A transfer is complete only when its IN and OUT ports have compatible path endpoints.
