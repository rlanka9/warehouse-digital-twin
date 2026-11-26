# v0.21.0 — Experiment Runner

Adds multi-scenario comparison to the Studio.

Default experiment:
- Baseline Waveless / 10 resources
- Baseline Waveless / 8 resources
- 40-order waves every 30 minutes / 10 resources

Metrics:
- orders arrived
- orders completed
- throughput/hour
- ending queue
- average utilization
- aisle wait

All runs use the same horizon and seed for controlled comparison.

Important implementation note:
v0.21's experiment runner is a fast headless analytical approximation using the same
demand and resource assumptions. The animated DES remains authoritative for route-level
behavior. A future release should execute the full DES kernel headlessly for each experiment
row and add replications/confidence intervals.
