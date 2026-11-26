from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys

import networkx as nx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.adapters.lagp import load_lagp
from padc_app.adapters.lqua import load_lqua
from padc_app.adapters.ltap import load_ltap
from padc_app.optimization.slotting_optimizer import (
    ConstraintSlottingOptimizer,
)
from padc_app.settings import load_config


def main():
    parser = argparse.ArgumentParser(
        description="Stage 15: Generate a constraint-based virtual slotting plan."
    )
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--lagp", required=True)
    parser.add_argument("--lqua", required=True)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--warehouse", "--dc", dest="warehouse", default="PA2")
    parser.add_argument("--config", default="config/padc.yaml")
    parser.add_argument("--max-moves", type=int, default=50)
    parser.add_argument("--trip-factor", type=float, default=1.0)
    parser.add_argument("--forward-days-supply", type=float, default=2.0)
    parser.add_argument(
        "--allow-occupied-targets",
        action="store_true",
        help="Allow currently occupied target bins. Default is empty bins only.",
    )
    parser.add_argument(
        "--reject-unknown-capacity",
        action="store_true",
        help="Reject target bins when material or bin weight capacity is unknown.",
    )
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    graph = nx.read_graphml(args.graph)
    config = load_config(args.config)

    optimizer = ConstraintSlottingOptimizer(
        graph=graph,
        warehouse=args.warehouse,
        bins=load_lagp(args.lagp),
        quants=load_lqua(args.lqua),
        config=config,
        trip_factor=args.trip_factor,
        forward_days_supply=args.forward_days_supply,
        empty_bins_only=not args.allow_occupied_targets,
        allow_unknown_capacity=not args.reject_unknown_capacity,
    )

    plan = optimizer.optimize(
        load_ltap(args.ltap),
        max_moves=args.max_moves,
    )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(plan.to_dict(), indent=2),
        encoding="utf-8",
    )

    print(json.dumps(plan.to_dict(), indent=2))


if __name__ == "__main__":
    main()
