from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys

import networkx as nx
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.adapters.ltap import load_ltap
from padc_app.optimization.slotting_optimizer import plan_overrides
from padc_app.simulation.order_path_simulator import OrderPathSimulator


def main():
    parser = argparse.ArgumentParser(
        description="Stage 19: Multi-stop order/picker path simulation."
    )
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--warehouse", default="PA2")
    parser.add_argument("--plan")
    parser.add_argument(
        "--group-mode",
        choices=["transfer_order", "picker_window"],
        default="transfer_order",
    )
    parser.add_argument(
        "--picker-window-minutes",
        type=int,
        default=30,
    )
    parser.add_argument(
        "--trip-factor",
        type=float,
        default=1.0,
    )
    parser.add_argument(
        "--max-two-opt-passes",
        type=int,
        default=3,
    )
    parser.add_argument(
        "--max-two-opt-stops",
        type=int,
        default=40,
    )
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    overrides = {}

    if args.plan:
        payload = json.loads(
            Path(args.plan).read_text(
                encoding="utf-8"
            )
        )
        overrides = plan_overrides(payload)

    simulator = OrderPathSimulator(
        nx.read_graphml(args.graph),
        args.warehouse,
        trip_factor=args.trip_factor,
        max_two_opt_passes=args.max_two_opt_passes,
        max_two_opt_stops=args.max_two_opt_stops,
    )

    rows, summary = simulator.simulate(
        load_ltap(args.ltap),
        group_mode=args.group_mode,
        picker_window_minutes=args.picker_window_minutes,
        overrides=overrides,
    )

    output = Path(args.output_dir)
    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    results_path = (
        output / "order_path_results.csv"
    )
    summary_path = (
        output / "order_path_summary.json"
    )

    pd.DataFrame(rows).to_csv(
        results_path,
        index=False,
    )

    summary_path.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "summary": summary,
                "outputs": {
                    "results": str(results_path),
                    "summary": str(summary_path),
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
