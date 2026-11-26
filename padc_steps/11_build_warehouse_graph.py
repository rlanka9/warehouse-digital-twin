from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.adapters.lagp import load_lagp
from padc_app.settings import load_config
from padc_app.spatial.warehouse_graph import (
    GraphBuildParameters,
    build_warehouse_graph,
    export_warehouse_graph,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lagp", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--config", default="config/padc.yaml")
    parser.add_argument("--zone-gap-ft", type=float, default=100.0)
    parser.add_argument("--zone-entry-offset-ft", type=float, default=20.0)
    parser.add_argument("--no-adjacent-aisles", action="store_true")
    args = parser.parse_args()

    cfg = load_config(args.config)
    travel = cfg.get("travel_model", {})
    mode = travel.get("mode", "discrete_order_picking")
    distances = travel.get("zone_distance_ft", {}).get(mode, {})

    default_distance = float(distances.get("default", 200))
    zone_distances = {
        str(k): float(v)
        for k, v in distances.items()
        if str(k) != "default"
    }

    params = GraphBuildParameters(
        aisle_spacing_ft=float(travel.get("aisle_spacing_ft", 12)),
        bay_spacing_ft=float(travel.get("bay_spacing_ft", 4)),
        level_spacing_ft=float(travel.get("level_penalty_ft", 2)),
        zone_gap_ft=args.zone_gap_ft,
        zone_entry_offset_ft=args.zone_entry_offset_ft,
        connect_adjacent_aisles=not args.no_adjacent_aisles,
        zone_distance_ft=zone_distances,
        default_zone_distance_ft=default_distance,
    )

    result = build_warehouse_graph(load_lagp(args.lagp), params)
    outputs = export_warehouse_graph(result, args.output_dir)

    print(json.dumps({
        "travel_mode": mode,
        "configured_zone_distances_ft": zone_distances,
        "default_zone_distance_ft": default_distance,
        "summary": result.summary,
        "outputs": {k: str(v) for k, v in outputs.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
