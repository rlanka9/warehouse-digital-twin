# v51.2B.8.9.41 — Runs Comparison + Warehouse Operational Baseline

## Purpose
Make completed WMS DES runs comparable and preserve the exact operating assumptions behind every result.

## Warehouse-provided operational baseline
The WMS DES now uses these observed components directly:
- Pick time: 6.89 sec
- Confirm / RF scan: 1.10 sec
- Align at rack: 6.24 sec
- Additional access time per higher level: 4.71 sec / level
- Pack / drop time: 86.49 sec / task
- Forklift base travel speed: 5 mph = 7.3333 ft/s
- Operating efficiency: 75%, giving 5.50 ft/s effective travel speed

Pick service time is calculated as:
`align + pick + confirm + (level - 1) * sec_per_level`.

The observed handling times are already measured operational times, so efficiency is not applied a second time to handling. Efficiency scales base travel speed only.

## Run traceability
Every completed run persists:
- scenario/run label
- forklift count
- WMS workload source and row count
- release mode
- operational parameter snapshot
- motion settings
- coverage
- throughput, cycle, wait, travel, utilization, blockage and backlog metrics
- distributions, hourly profile and resource statistics

## Runs comparison
New `/runs` page:
- select 2–6 completed runs
- first selected run is the baseline
- compare throughput, average/P95 cycle, average/P95 wait, travel, utilization, blocked time, end backlog and completions
- show delta % vs baseline
- show operational assumptions side-by-side
- automatically flag whether the comparison is controlled (same workload + same operating assumptions)

## Analytics
The Analytics page now displays the operational assumptions used in the run and links to Runs Comparison.

## Validation
- Python compilation: pass
- Browser JavaScript syntax: pass
- Full automated suite: 335 passed
