# Stage 1 Profile — Before vs After

Benchmark: 500 orders, 8 workers, `graph_nearest` dispatch, bundled reference physical network, playback logging.

| Metric | Before | After |
|---|---:|---:|
| Wall time | 2.6608 s | 0.6000 s |
| Function calls | 7,321,159 | 1,523,829 |
| `shortest_path` cumulative time | 2.282 s | 0.229 s |
| Distance checks | 125,250 | 125,250 |
| Static path computations/cache misses | ~126,250 Dijkstra calls | 24 cache misses |
| Path cache hits | 0 | 126,226 |
| Event rows (`playback`) | 13,102 | 13,102 |

Result: approximately **4.4x faster** while preserving default simulation/logging behavior.

The new dominant cost is no longer Dijkstra; it is nearest-task scoring over the pending task pool. That is the next performance target if needed for very large demand pools.
