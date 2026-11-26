# v0.25.13 — Multimodal Material-Flow Transfer Network

Adds first-class Transfer / Handoff points to the Warehouse Layout Designer.

## Supported transfers
Transfer points can connect any configured input/output mode, including inter-mode and intra-mode handoffs:
- Forklift → Conveyor
- AMR → Conveyor
- AGV → Conveyor
- Picker/Walk → Conveyor
- Cart → Conveyor
- Forklift → AMR / AMR → Forklift
- Forklift → Forklift
- AMR → AMR
- Conveyor → Conveyor
- Any other pair among Walk, Forklift, AMR, AGV, Conveyor, Cart

## Transfer semantics
Each transfer stores input mode, output mode, operation, transfer time, buffer capacity, queue discipline, and enabled state. The generated graph uses schema `warehouse-travel-graph-v1.2` and emits semantic transfer nodes plus inbound/outbound transfer edges. Transfer validation flags a handoff if either side cannot find a compatible travel-network node within 30 ft.

## Designer usage
Choose **Transfer / Handoff**, click the physical drop/handoff point, select it, and configure the modes in Properties. Draw the relevant travel paths so their endpoints/nodes are at or close to the transfer point. This models the load changing transport mode while the delivering resource becomes available for another task.
