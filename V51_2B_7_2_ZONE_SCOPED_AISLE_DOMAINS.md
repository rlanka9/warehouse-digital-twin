# v51.2B.7.2 — Zone-Scoped Aisle Domains

## Purpose
Generalize aisle reconstruction so each zone owns its own exact WMS aisle set and its own drawing evidence. Aisle IDs are never expanded from min/max ranges.

## Layout hierarchy
Recommended authoring path:

Warehouse → Zone (optional) → WMS Aisle → Position/Bay → Level → Bin

Storage Type remains composition metadata after the aisle is selected/built.

## Exact aisle domains
For each selected zone strategy, the hierarchy now produces `aisle_domains`.
Each domain contains:
- zone identity
- exact distinct WMS aisle values
- per-aisle bin count
- exact position values
- exact level values
- mixed storage-type composition

Example:
- E: 00, 01, 02, 03, 04, 05, 06, 07, 08
- W: 01 ... 13
- sparse case: 01, 02, 04, 07 remains 01, 02, 04, 07 (03/05/06 are not invented)

## Drawing evidence is per zone
The Spatial Master UI keeps independent state for every zone/domain:
- drawing analysis region
- printed aisle sequence
- orientation
- detected/manual label evidence
- WMS reconciliation
- drawing-guided aisle plan

Switching between zones restores that zone's prior evidence.

## No-zone warehouses
When no meaningful zone exists, one `__NO_ZONE__` aisle domain is created and the workflow starts directly at WMS Aisle.

## Identity rule
Operational aisle identity must include warehouse/zone context. An aisle numbered 01 in E is not the same physical aisle as aisle 01 in W/P/R.
