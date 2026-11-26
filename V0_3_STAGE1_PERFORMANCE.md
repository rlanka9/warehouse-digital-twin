# V0.3 Stage 1 — Performance Baseline

Behavior-preserving performance work before motion/traffic physics changes.

## Implemented
- Static shortest-path cache for `(start, end, actor_mode)`; dynamic-routing paths bypass cache.
- Path-cache hit/miss/entry metrics in runtime summary.
- Bin `access_levels` lookup precomputed once per runtime rather than rebuilt per task.
- `Resource.queue` and task waiter queues use `deque`; resource busy time is tracked per request.
- TaskPool wakes only the number of workers needed for newly available work.
- Process strategies are instantiated once per ProcessEngine.
- Runtime logging levels: `playback` (default), `analysis`, `summary`, `off`.

## Compatibility
`playback` remains the default, so existing live UI/event behavior is preserved unless a lower logging level is explicitly configured.
