# v51.2B.8.9.40 — AS-IS Validation Analytics

This build adds a validation layer on top of the WMS-driven DES so an AS-IS warehouse replay can be compared with observed warehouse performance.

## Analytics derived from the authoritative DES event stream
- orders released/completed and completion percentage
- completion throughput (orders/hour)
- average, median and P95 order cycle time
- average and P95 task queue wait
- average and P95 task service time
- total travel and average travel per completed task
- aggregate and per-resource utilization
- traffic conflicts and blocked minutes
- average and P95 pick dwell
- hourly released / completed / backlog profile
- WMS spatial and network coverage

## Observed AS-IS baseline
The Analytics page accepts only user-supported observed values. Missing actual values remain unscored. Comparisons show simulated, observed, delta, delta %, and a simple tolerance classification:
- within 10%: good
- 10–20%: watch
- over 20%: poor

The fidelity score is computed only across observed metrics supplied and is intended as a calibration aid, not proof of overall model validity.

## Run history
Completed-run analytics are retained under `.studio_state/simulation_runs` (latest 50). The observed baseline is persisted under `.studio_state/observed_as_is_baseline.json` so repeated calibration runs can be compared over time.

## Validation
- JavaScript syntax validation passed.
- Python compile passed.
- Full regression suite: 334 / 334 tests passed.
