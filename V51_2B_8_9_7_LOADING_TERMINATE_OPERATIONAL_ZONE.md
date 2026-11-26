# v51.2B.8.9.7 — Loading + Terminate Operational Zone

Designer operational zones now support an explicit `loading` role and a persisted `terminate` flag.

## Behavior
- `Role = Loading` is available in Operational / Drop Zone properties.
- `Terminate process here` marks the operational zone as a process endpoint.
- Terminal zones require an input connection but intentionally expose no output port.
- Output mode is disabled in the UI when Terminate is selected.
- Graph/runtime export carries `terminate: true` on the operational-zone node.
- A terminating Loading/Shipping zone can satisfy the final Outbound Ship validation step.

This keeps warehouse-process validation aligned with the Designer model and avoids fake downstream connectors after loading/shipping completion.
