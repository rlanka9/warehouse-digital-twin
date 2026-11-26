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
from padc_app.analytics.travel_heatmap import TravelHeatmapAnalyzer, export_heatmap


def main():
    parser = argparse.ArgumentParser(description="Stage 14: Generate graph-based travel heatmap analytics.")
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--warehouse", "--dc", dest="warehouse", default="PA2")
    parser.add_argument("--trip-factor", type=float, default=1.0)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    graph = nx.read_graphml(args.graph)
    events = load_ltap(args.ltap)

    analyzer = TravelHeatmapAnalyzer(
        graph,
        args.warehouse,
        trip_factor=args.trip_factor,
    )
    result = analyzer.analyze(events)
    paths = export_heatmap(result, args.output_dir)

    print(json.dumps({
        "summary": result.summary,
        "outputs": {key: str(value) for key, value in paths.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
