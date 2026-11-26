from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys

import networkx as nx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.adapters.ltap import load_ltap
from padc_app.replay.graph_replay import GraphReplayEngine
from padc_app.settings import load_config


def main():
    parser = argparse.ArgumentParser(
        description="Replay outbound LTAP picks using the Phase 2 warehouse graph."
    )
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--warehouse", "--dc", dest="warehouse", default="PA2")
    parser.add_argument("--config", default="config/padc.yaml")
    parser.add_argument("--trip-factor", type=float, default=1.0)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    config = load_config(args.config)
    travel = config.get("travel_model", {})

    graph = nx.read_graphml(args.graph)
    events = load_ltap(args.ltap)

    engine = GraphReplayEngine(
        graph,
        args.warehouse,
        walking_speed_ft_per_sec=float(
            travel.get("walking_speed_ft_per_sec", 4.0)
        ),
        pick_handling_seconds=float(
            travel.get("pick_handling_seconds", 12)
        ),
        confirmation_seconds=float(
            travel.get("confirmation_seconds", 4)
        ),
        trip_factor=args.trip_factor,
    )

    result = engine.replay(events).to_dict()

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
