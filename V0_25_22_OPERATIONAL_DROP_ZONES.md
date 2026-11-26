# v0.25.22 — Operational / Drop Zones

Adds first-class operational work zones to the Warehouse Layout Designer.

## Pack Drop workflow
1. Choose **Operational / Drop Zone** in Structure.
2. Click the desired pack/drop location. A circular **Pack Drop P#** object is created.
3. Configure role, capacity, queue capacity, packer/resource count, processing time, input mode, and output mode.
4. Start/end compatible travel paths directly on the visible IN/OUT ports, or select the zone and use **Connect Selected to Compatible Network** to connect nearby compatible networks.

## Semantics
Operational zones separate movement from work. A load arrives through the input port, may queue, consumes operational capacity/resources for the configured processing time, then becomes available at the output port. The graph schema is `warehouse-travel-graph-v1.5` and exports operational zone/process/port nodes.

Default Pack Drop: circular, Forklift input, Conveyor output, capacity 2, queue 6, 2 resources, 60-second process time.
