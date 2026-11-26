from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import csv

from .core import Environment, Resource
from .model import Order, OrderResult, SimulationLog


class WarehouseSimulation:
    def __init__(self, cfg: dict, orders: list[Order]):
        self.cfg = cfg
        self.orders = orders
        self.env = Environment()
        r = cfg["resources"]
        self.pickers = Resource(self.env, int(r["pickers"]), "pickers")
        self.packers = Resource(self.env, int(r["packers"]), "packers")
        self.docks = Resource(self.env, int(r["docks"]), "docks")
        self.log = SimulationLog()
        self.results: list[OrderResult] = []

    def run(self) -> dict:
        for order in self.orders:
            self.env.process(self._order_process(order))
        self.env.run()
        return self.summary()

    def _order_process(self, order: Order):
        if order.release_minute > self.env.now:
            yield self.env.timeout(order.release_minute - self.env.now)

        result = OrderResult(order_id=order.order_id, release_time=self.env.now)
        self.log.add(self.env.now, order.order_id, "ORDER_RELEASED", order.source_zone)

        # PICK: request picker -> travel -> handle lines -> travel to staging
        picker_req = self.pickers.request()
        yield picker_req
        result.start_pick = self.env.now
        result.picker_wait = self.env.now - result.release_time
        self.log.add(self.env.now, order.order_id, "PICKER_ASSIGNED")

        travel_to_pick = self._travel_minutes(order.distance_to_pick_ft, "picker")
        travel_to_stage = self._travel_minutes(order.distance_to_stage_ft, "picker")
        handling = self._pick_handling_minutes(order.pick_lines)
        result.travel_minutes += travel_to_pick + travel_to_stage
        result.total_distance_ft += order.distance_to_pick_ft + order.distance_to_stage_ft

        self.log.add(self.env.now, order.order_id, "TRAVEL_TO_PICK_START", f"{order.distance_to_pick_ft:.1f} ft")
        yield self.env.timeout(travel_to_pick)
        self.log.add(self.env.now, order.order_id, "PICK_START", f"{order.pick_lines} lines")
        yield self.env.timeout(handling)
        self.log.add(self.env.now, order.order_id, "PICK_COMPLETE")
        yield self.env.timeout(travel_to_stage)
        self.log.add(self.env.now, order.order_id, "STAGED")
        result.finish_pick = self.env.now
        self.pickers.release(picker_req)

        # PACK
        pack_request_time = self.env.now
        pack_req = self.packers.request()
        yield pack_req
        result.start_pack = self.env.now
        result.packer_wait = self.env.now - pack_request_time
        self.log.add(self.env.now, order.order_id, "PACK_START")
        yield self.env.timeout(float(self.cfg["process_times"]["packing_minutes"]))
        result.finish_pack = self.env.now
        self.log.add(self.env.now, order.order_id, "PACK_COMPLETE")
        self.packers.release(pack_req)

        # DOCK / LOAD
        dock_request_time = self.env.now
        dock_req = self.docks.request()
        yield dock_req
        result.start_dock = self.env.now
        result.dock_wait = self.env.now - dock_request_time
        self.log.add(self.env.now, order.order_id, "DOCK_ASSIGNED")
        yield self.env.timeout(float(self.cfg["process_times"]["loading_minutes"]))
        result.complete_time = self.env.now
        result.cycle_minutes = result.complete_time - result.release_time
        self.log.add(self.env.now, order.order_id, "ORDER_COMPLETE")
        self.docks.release(dock_req)
        self.results.append(result)

    def _travel_minutes(self, distance_ft: float, resource_type: str) -> float:
        speed = float(self.cfg["travel"][f"{resource_type}_speed_ft_per_sec"])
        return distance_ft / speed / 60.0

    def _pick_handling_minutes(self, lines: int) -> float:
        p = self.cfg["process_times"]
        seconds = float(p["pick_fixed_seconds"]) + lines * float(p["pick_per_line_seconds"])
        return seconds / 60.0

    def summary(self) -> dict:
        if not self.results:
            return {}
        end = max(r.complete_time for r in self.results)
        cycle = [r.cycle_minutes for r in self.results]
        cycle_sorted = sorted(cycle)
        idx95 = min(len(cycle_sorted) - 1, int(0.95 * len(cycle_sorted)))
        total_wait = sum(r.picker_wait + r.packer_wait + r.dock_wait for r in self.results)
        total_distance = sum(r.total_distance_ft for r in self.results)
        return {
            "scenario": self.cfg.get("name", "unnamed"),
            "orders_completed": len(self.results),
            "simulation_end_minute": round(end, 3),
            "throughput_orders_per_hour": round(len(self.results) / end * 60.0, 3) if end else 0.0,
            "avg_cycle_minutes": round(sum(cycle) / len(cycle), 3),
            "p95_cycle_minutes": round(cycle_sorted[idx95], 3),
            "avg_wait_minutes": round(total_wait / len(self.results), 3),
            "total_distance_ft": round(total_distance, 1),
            "avg_distance_per_order_ft": round(total_distance / len(self.results), 1),
            "picker_utilization": round(self.pickers.utilization(end), 4),
            "packer_utilization": round(self.packers.utilization(end), 4),
            "dock_utilization": round(self.docks.utilization(end), 4),
        }

    def write_results(self, output_dir: Path) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        self.log.write_csv(output_dir / "event_log.csv")
        if self.results:
            with (output_dir / "order_results.csv").open("w", newline="", encoding="utf-8") as f:
                fields = list(asdict(self.results[0]).keys())
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                for r in sorted(self.results, key=lambda x: x.order_id):
                    w.writerow(asdict(r))
