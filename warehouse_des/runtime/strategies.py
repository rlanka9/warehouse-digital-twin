from __future__ import annotations
import re
from collections import defaultdict
from .model import PickTask


def _physical_leaf(location: str) -> str:
    """Extract the bin/business leaf from supported physical identities.

    Examples:
      400/W074505 -> W074505
      PA2/400/W074505 -> W074505
      BIN::PA2::400::W074505 -> W074505
      W074505 -> W074505
    """
    if not location:
        return ""
    s = str(location).strip()
    if "::" in s:
        return s.split("::")[-1]
    if "/" in s:
        return s.split("/")[-1]
    return s


def zone_of(location: str) -> str:
    leaf = _physical_leaf(location)
    if not leaf:
        return "UNKNOWN"
    m = re.match(r"([A-Za-z]+)", leaf)
    return m.group(1).upper() if m else "UNKNOWN"


def aisle_of(location: str) -> str:
    leaf = _physical_leaf(location).upper()
    if not leaf:
        return "UNKNOWN"
    m = re.match(r"([A-Z]+)(\d{2})", leaf)
    if m:
        return f"{m.group(1)}{m.group(2)}"
    return zone_of(leaf)


def task_generation(orders, mode="discrete_order", batch_size=4):
    tasks = []
    if mode == "discrete_order":
        for o in orders:
            tasks.append(PickTask(
                id=f"T-{o.id}", order_ids=[o.id], stops=list(o.stops),
                priority=o.priority, wave_id=o.wave_id, attributes=dict(o.attributes or {})
            ))
        return tasks

    if mode == "line":
        for o in orders:
            for i, stop in enumerate(o.stops, 1):
                attrs=dict(o.attributes or {})
                rows=list(attrs.get("wm_rows") or [])
                if rows:
                    attrs["wm_rows"]=[rows[i-1]] if i-1 < len(rows) else []
                tasks.append(PickTask(
                    id=f"T-{o.id}-{i:03d}", order_ids=[o.id], stops=[stop],
                    priority=o.priority, wave_id=o.wave_id, zone=zone_of(stop), attributes=attrs
                ))
        return tasks

    if mode == "zone":
        for o in orders:
            grouped = defaultdict(list)
            for stop in o.stops:
                grouped[zone_of(stop)].append(stop)
            for zone, stops in grouped.items():
                tasks.append(PickTask(
                    id=f"T-{o.id}-{zone}", order_ids=[o.id], stops=stops,
                    priority=o.priority, wave_id=o.wave_id, zone=zone
                ))
        return tasks

    if mode == "batch":
        ordered = list(orders)
        for i in range(0, len(ordered), max(1, int(batch_size))):
            batch = ordered[i:i+max(1, int(batch_size))]
            stops = []
            for o in batch:
                stops.extend(o.stops)
            tasks.append(PickTask(
                id=f"BATCH-{i//max(1,int(batch_size))+1:04d}",
                order_ids=[o.id for o in batch],
                stops=stops,
                priority=min(o.priority for o in batch),
                wave_id=batch[0].wave_id if batch else None
            ))
        return tasks

    raise ValueError(f"Unsupported task generation mode: {mode}")


def choose_task(tasks, worker, mode="fifo"):
    if not tasks:
        return None
    if mode == "fifo":
        return min(tasks, key=lambda t: (t.created_at, t.id))
    if mode == "priority":
        return min(tasks, key=lambda t: (t.priority, t.created_at, t.id))
    if mode == "same_zone":
        wz = zone_of(worker.location)
        same = [t for t in tasks if (t.zone or (zone_of(t.stops[0]) if t.stops else None)) == wz]
        pool = same or tasks
        return min(pool, key=lambda t: (t.priority, t.created_at, t.id))
    if mode == "nearest":
        # Lightweight fallback when no physical graph is loaded.
        wa = aisle_of(worker.location)
        wz = zone_of(worker.location)
        def score(t):
            stop = t.stops[0] if t.stops else "UNKNOWN"
            ta, tz = aisle_of(stop), zone_of(stop)
            return (0 if ta == wa else 1 if tz == wz else 2, t.priority, t.created_at, t.id)
        return min(tasks, key=score)
    raise ValueError(f"Unsupported dispatch mode: {mode}")
