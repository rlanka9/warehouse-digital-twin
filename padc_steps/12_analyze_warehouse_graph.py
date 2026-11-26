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

from padc_app.spatial.warehouse_graph import shortest_path_to_shipping


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect the generated warehouse graph and test routes."
    )
    parser.add_argument("--graph", required=True)
    parser.add_argument("--warehouse", default="PA2")
    parser.add_argument("--storage-type")
    parser.add_argument("--storage-bin")
    parser.add_argument("--output")
    args = parser.parse_args()

    graph = nx.read_graphml(args.graph)

    report = {
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
        "connected_components": (
            nx.number_connected_components(graph)
            if not graph.is_directed()
            else None
        ),
        "is_connected": (
            nx.is_connected(graph)
            if not graph.is_directed() and graph.number_of_nodes() > 0
            else None
        ),
    }

    if args.storage_type and args.storage_bin:
        report["route"] = shortest_path_to_shipping(
            graph,
            args.warehouse,
            args.storage_type,
            args.storage_bin,
        )

    if args.output:
        Path(args.output).write_text(
            json.dumps(report, indent=2),
            encoding="utf-8",
        )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
