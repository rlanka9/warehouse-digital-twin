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

from padc_app.spatial.lane_network import build_lane_network, load_lane_config


def main():
    p = argparse.ArgumentParser(description="Stage 30: Build PA2 warehouse lane network.")
    p.add_argument("--lagp", required=True)
    p.add_argument("--config")
    p.add_argument("--output-dir", required=True)
    a = p.parse_args()

    bins = pd.read_csv(a.lagp, dtype=str, keep_default_na=False, low_memory=False)
    config = load_lane_config(a.config)

    graph, bin_map, summary = build_lane_network(bins, config)

    out = Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    graph_path = out / "lane_network.graphml"
    bin_map_path = out / "lane_bin_map.csv"
    lane_master_path = out / "lane_master.csv"
    summary_path = out / "lane_network_summary.json"

    nx.write_graphml(graph, graph_path)
    bin_map.to_csv(bin_map_path, index=False)

    lane_rows = []
    for left, right, attrs in graph.edges(data=True):
        if attrs.get("lane_type") == "BIN_ACCESS":
            continue
        lane_rows.append({
            "lane_id": attrs.get("lane_id"),
            "lane_type": attrs.get("lane_type"),
            "zone": attrs.get("zone"),
            "from_node": left,
            "to_node": right,
            "length_ft": attrs.get("length_ft"),
            "capacity": attrs.get("capacity"),
        })

    pd.DataFrame(lane_rows).to_csv(lane_master_path, index=False)

    summary_path.write_text(
        json.dumps(summary.to_dict(), indent=2),
        encoding="utf-8",
    )

    print(json.dumps({
        **summary.to_dict(),
        "outputs": {
            "graph": str(graph_path),
            "bin_map": str(bin_map_path),
            "lane_master": str(lane_master_path),
            "summary": str(summary_path),
        },
    }, indent=2))


if __name__ == "__main__":
    main()
