from __future__ import annotations
import math

def release_time(order, cfg):
    mode = cfg.get("mode", "continuous")
    if mode in ("continuous", "waveless", "historical"):
        # Historical WMS replay preserves the imported task/order release time.
        # No synthetic smoothing or wave bucketing is applied.
        return float(order.release_time)
    if mode == "wave":
        interval = max(1.0, float(cfg.get("wave_interval_minutes", 120)))
        start = float(cfg.get("first_wave_minute", 0))
        if order.release_time <= start:
            return start
        bucket = math.ceil((order.release_time - start) / interval)
        return start + bucket * interval
    raise ValueError(f"Unsupported release mode: {mode}")

def wave_id_for(time_min, cfg):
    if cfg.get("mode") != "wave":
        return None
    start = float(cfg.get("first_wave_minute", 0))
    interval = max(1.0, float(cfg.get("wave_interval_minutes", 120)))
    n = int(round((time_min - start) / interval)) + 1
    return f"WAVE-{n:03d}"
