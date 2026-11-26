# v0.20.0 — Run Configuration
Combines independent Demand + Supply with horizon and deterministic random seed.

Run Config supports:
- named run
- demand profile
- supply profile
- horizon
- random seed
- playback speed
- save/delete profile
- apply + reset

Built-in comparison-ready profiles include baseline waveless, 40-order/30-minute waves,
peak waveless demand, and 10/8/6-resource supply choices.

The seed controls simulation random choices so future experiment comparisons can use
the same stochastic realization across different supply configurations.
