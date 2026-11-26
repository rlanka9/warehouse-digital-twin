from __future__ import annotations

import argparse
import csv
import json
from copy import deepcopy
from pathlib import Path
import yaml

from .model import generate_orders, load_orders_csv
from .simulation import WarehouseSimulation


def load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_one(path: Path, output_root: Path, orders_file: Path | None = None) -> dict:
    cfg = load_yaml(path)
    if orders_file:
        orders = load_orders_csv(orders_file)
    else:
        orders = generate_orders(cfg)
    sim = WarehouseSimulation(cfg, orders)
    summary = sim.run()
    out = output_root / path.stem
    sim.write_results(out)
    with (out / "summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description="Warehouse discrete-event simulator v0.1")
    p.add_argument("scenario", nargs="+", help="One or more YAML scenario files")
    p.add_argument("--orders", help="Optional input orders CSV")
    p.add_argument("--output", default="results", help="Output folder")
    args = p.parse_args()

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    orders = Path(args.orders) if args.orders else None
    summaries = [run_one(Path(s), output, orders) for s in args.scenario]

    columns = [
        "scenario", "orders_completed", "simulation_end_minute",
        "throughput_orders_per_hour", "avg_cycle_minutes", "p95_cycle_minutes",
        "avg_wait_minutes", "avg_distance_per_order_ft",
        "picker_utilization", "packer_utilization", "dock_utilization"
    ]
    with (output / "scenario_comparison.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        for s in summaries:
            w.writerow({k: s.get(k) for k in columns})

    print("\nScenario comparison")
    print("-" * 112)
    print(f"{'Scenario':26} {'Orders':>7} {'Thr/hr':>8} {'AvgCycle':>10} {'P95Cycle':>10} {'AvgWait':>9} {'PickUtil':>9}")
    for s in summaries:
        print(f"{s['scenario'][:26]:26} {s['orders_completed']:7d} {s['throughput_orders_per_hour']:8.2f} "
              f"{s['avg_cycle_minutes']:10.2f} {s['p95_cycle_minutes']:10.2f} {s['avg_wait_minutes']:9.2f} {s['picker_utilization']:9.1%}")
    print(f"\nDetailed output: {output.resolve()}")


if __name__ == "__main__":
    main()
