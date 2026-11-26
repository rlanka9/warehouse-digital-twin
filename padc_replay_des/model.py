from __future__ import annotations

import csv
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


@dataclass
class Order:
    order_id: str
    release_minute: float
    source_zone: str
    distance_to_pick_ft: float
    distance_to_stage_ft: float
    pick_lines: int = 1
    priority: int = 1


@dataclass
class OrderResult:
    order_id: str
    release_time: float
    start_pick: float = 0.0
    finish_pick: float = 0.0
    start_pack: float = 0.0
    finish_pack: float = 0.0
    start_dock: float = 0.0
    complete_time: float = 0.0
    picker_wait: float = 0.0
    packer_wait: float = 0.0
    dock_wait: float = 0.0
    travel_minutes: float = 0.0
    total_distance_ft: float = 0.0
    cycle_minutes: float = 0.0


@dataclass
class EventRecord:
    time: float
    order_id: str
    event: str
    detail: str = ""


@dataclass
class SimulationLog:
    events: list[EventRecord] = field(default_factory=list)

    def add(self, time: float, order_id: str, event: str, detail: str = "") -> None:
        self.events.append(EventRecord(time, order_id, event, detail))

    def write_csv(self, path: Path) -> None:
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["time_min", "order_id", "event", "detail"])
            for e in sorted(self.events, key=lambda x: (x.time, x.order_id)):
                w.writerow([round(e.time, 4), e.order_id, e.event, e.detail])


def generate_orders(cfg: dict) -> list[Order]:
    demand = cfg["demand"]
    n = int(demand.get("orders", 100))
    horizon = float(demand.get("release_window_minutes", 480))
    seed = int(cfg.get("seed", 42))
    rnd = random.Random(seed)
    zones = demand.get("zones", {"W": 1.0})
    names = list(zones)
    weights = [float(zones[z]) for z in names]
    min_dist = float(demand.get("distance_to_pick_ft", {}).get("min", 80))
    max_dist = float(demand.get("distance_to_pick_ft", {}).get("max", 900))
    stage_min = float(demand.get("distance_to_stage_ft", {}).get("min", 80))
    stage_max = float(demand.get("distance_to_stage_ft", {}).get("max", 700))
    lines_min = int(demand.get("pick_lines", {}).get("min", 1))
    lines_max = int(demand.get("pick_lines", {}).get("max", 4))

    arrivals = sorted(rnd.uniform(0, horizon) for _ in range(n))
    return [
        Order(
            order_id=f"ORD-{i+1:05d}",
            release_minute=arrivals[i],
            source_zone=rnd.choices(names, weights=weights, k=1)[0],
            distance_to_pick_ft=rnd.uniform(min_dist, max_dist),
            distance_to_stage_ft=rnd.uniform(stage_min, stage_max),
            pick_lines=rnd.randint(lines_min, lines_max),
        )
        for i in range(n)
    ]


def load_orders_csv(path: Path) -> list[Order]:
    orders: list[Order] = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            orders.append(Order(
                order_id=row["order_id"],
                release_minute=float(row["release_minute"]),
                source_zone=row.get("source_zone", "UNKNOWN"),
                distance_to_pick_ft=float(row["distance_to_pick_ft"]),
                distance_to_stage_ft=float(row["distance_to_stage_ft"]),
                pick_lines=int(row.get("pick_lines", 1)),
                priority=int(row.get("priority", 1)),
            ))
    return orders
