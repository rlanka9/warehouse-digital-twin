# v51.2B.8.9.6 — Designer Warehouse Process Validation

## Product flow

Spatial Master is the WMS-derived physical master. Designer completes the executable warehouse model by adding the authoritative travel network and operational objects, selecting the WMS-driven warehouse process scope, and validating that the selected process is physically supported before simulation.

`WMS → Spatial Master → Designer network + process validation → Simulation`

## Designer process scope

Designer now persists a `process_config` on each warehouse project with independently selectable:

- Outbound
- Inbound
- Internal / bin-to-bin

### Outbound optional steps

- Picking
- Drop / Induction
- Packing / Consolidation
- Shipping Staging
- Loading
- Ship

### Inbound optional steps

- Receiving / Unload
- De-palletize / Breakdown
- QA / Inspection
- Inbound Staging
- Putaway

### Internal optional steps

- Source Pick
- Travel
- Destination Putaway
- Confirm

## Validation

The process validator checks selected steps against Designer objects rather than allowing arbitrary process drawing. Examples:

- Picking / Putaway require rack access plus a travel network.
- Drop / Induction requires a Drop/Consolidation operational zone or transfer point.
- Packing requires Pack/Consolidation.
- Staging requires a Staging operational zone.
- Loading / Ship require shipping/loading operational objects or a dock/station.
- Receiving requires a receiving operational object or dock/station.
- Inspection requires an Inspection/QA operational zone.

Apply to Simulation now requires at least one warehouse process and blocks if a selected process step is not supported by the current Designer model.

## Runtime handoff

The selected `process_config` is included in `warehouse-simulation-runtime-v3`, alongside layout, demand, supply, and scenarios. This makes process intent part of the executable warehouse project rather than a separate generic process canvas.
