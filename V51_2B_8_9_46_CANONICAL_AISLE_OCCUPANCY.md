# v51.2B.8.9.46 — Canonical Physical-Aisle Occupancy

Fixes a remaining live-DES case where edges belonging to one physical aisle could carry different legacy control-group names. The runtime could therefore release one lock and acquire another while the forklift was still inside the same aisle.

- Canonical lock key is now `AISLE::<physical_aisle_id>`.
- Edge-authored legacy `control_group` values cannot split a semantic aisle into multiple occupancy resources.
- Geometry-recovered legacy edges inherit `traffic_control.physical_aisle_id` when available.
- Rack-access spurs and aisle path segments therefore contend for the same capacity-1 resource.
