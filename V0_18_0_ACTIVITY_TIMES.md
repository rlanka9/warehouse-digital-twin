# v0.18.0 — Pick and Pack Service Times

Explicit service-time states are now part of the simulation clock.

Pick service:
  (alignment base + (bin level - 1) * height seconds/level + physical pick + confirmation) / resource efficiency

Default assumptions:
- forklift alignment: 4 sec
- height penalty: 2.5 sec per level above level 1
- physical pick: 12 sec
- confirmation: 4 sec

Pack service:
  pack drop base / resource efficiency
Default: 18 sec.

The picker/forklift actor remains physically at the bin during PICKING AT BIN and at Pack during DROPPING AT PACK.
These times therefore affect elapsed time, throughput, utilization, queues and cycle time.
Values are configurable per resource and are intended for later PA2 calibration.
