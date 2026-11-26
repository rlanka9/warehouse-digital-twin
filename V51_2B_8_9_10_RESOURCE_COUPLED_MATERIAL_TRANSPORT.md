# v51.2B.8.9.10 — Resource-Coupled Material Transport

Post-drop material movement now respects the configured transport mode on every operational-zone leg.

## Forklift / AMR legs

Material does not move independently. The runtime:

1. waits for transport capacity,
2. assigns a physical carrier,
3. sends the carrier empty to the material pickup location,
4. attaches the material to the carrier,
5. moves carrier + material together over the authoritative travel network,
6. detaches the material at the destination, and
7. releases the carrier for another task.

Picking vehicle work and post-drop transport share the same configured vehicle-capacity resource, preventing total vehicle usage from exceeding supply.

## Conveyor legs

Conveyor remains an independent material movement mode and requires a conveyor-compatible route.

## Playback

`MATERIAL_MOVE_BEGIN` includes `carrier_id` for resource-carried legs. The live renderer derives the material position directly from the assigned carrier so the two cannot visually diverge.

New runtime events include `MATERIAL_WAIT_FOR_TRANSPORT`, `TRANSPORT_ASSIGNED`, `MATERIAL_ATTACH`, `MATERIAL_DETACH`, and `TRANSPORT_RELEASED`.
