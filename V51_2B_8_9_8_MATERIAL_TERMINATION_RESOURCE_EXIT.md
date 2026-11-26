# v51.2B.8.9.8 — Material Termination vs Resource Exit

Corrects the semantics of Operational Zone termination.

- `terminate=true` terminates the material/order process after the zone operation completes.
- It does **not** terminate the forklift/AMR/cart resource route.
- Operational zones always retain both IN and OUT resource ports.
- The OUT mode remains configurable even when the material/order flow terminates.
- Graph export now keeps `connected_output` as the real resource-network connection state and exports `material_flow_terminated` separately.
- Loading can therefore behave as: goods loaded to truck → order/load completes, while forklift exits the dock and returns to the travel network/resource pool.
