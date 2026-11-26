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
from padc_app.optimization.slotting_optimizer import plan_overrides


def main():
    parser = argparse.ArgumentParser(
        description="Stage 16: Replay historical picks against an approved virtual slotting plan."
    )
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--warehouse", "--dc", dest="warehouse", default="PA2")
    parser.add_argument("--trip-factor", type=float, default=1.0)
    parser.add_argument("--walking-speed-ft-per-sec", type=float, default=4.0)
    parser.add_argument("--pick-handling-seconds", type=float, default=12.0)
    parser.add_argument("--confirmation-seconds", type=float, default=4.0)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    graph = nx.read_graphml(args.graph)
    shipping = f"SHIPPING::{args.warehouse}"

    routing_graph = nx.subgraph_view(
        graph,
        filter_edge=lambda s, t: bool(
            graph.edges[s, t].get("walkable", True)
        ),
    )

    distance_from_shipping = nx.single_source_dijkstra_path_length(
        routing_graph,
        shipping,
        weight="distance_ft",
    )

    plan = json.loads(
        Path(args.plan).read_text(encoding="utf-8")
    )
    overrides = plan_overrides(plan)

    events = load_ltap(args.ltap)

    baseline_distance = 0.0
    scenario_distance = 0.0
    routed = 0
    moved_event_count = 0
    unrouted = 0

    per_material = {}

    for event in events:
        if not event.material or not event.source_bin:
            continue

        baseline_node = (
            f"BIN::{args.warehouse}::"
            f"{event.source_type}::{event.source_bin}"
        )
        baseline = distance_from_shipping.get(baseline_node)

        if baseline is None:
            unrouted += 1
            continue

        baseline = float(baseline) * args.trip_factor

        target = overrides.get(event.material)

        if target:
            target_type, target_bin = target
            scenario_node = (
                f"BIN::{args.warehouse}::"
                f"{target_type}::{target_bin}"
            )
            scenario = distance_from_shipping.get(scenario_node)

            if scenario is None:
                scenario = baseline
            else:
                scenario = float(scenario) * args.trip_factor
                moved_event_count += 1
        else:
            scenario = baseline

        routed += 1
        baseline_distance += baseline
        scenario_distance += scenario

        metric = per_material.setdefault(
            event.material,
            {
                "pick_count": 0,
                "baseline_distance_ft": 0.0,
                "scenario_distance_ft": 0.0,
                "moved": bool(target),
            },
        )
        metric["pick_count"] += 1
        metric["baseline_distance_ft"] += baseline
        metric["scenario_distance_ft"] += scenario

    savings = baseline_distance - scenario_distance

    baseline_travel_seconds = (
        baseline_distance / args.walking_speed_ft_per_sec
        if args.walking_speed_ft_per_sec
        else 0
    )
    scenario_travel_seconds = (
        scenario_distance / args.walking_speed_ft_per_sec
        if args.walking_speed_ft_per_sec
        else 0
    )

    handling_seconds = routed * (
        args.pick_handling_seconds
        + args.confirmation_seconds
    )

    baseline_work_seconds = (
        baseline_travel_seconds + handling_seconds
    )
    scenario_work_seconds = (
        scenario_travel_seconds + handling_seconds
    )

    material_results = []
    for material, metric in per_material.items():
        material_savings = (
            metric["baseline_distance_ft"]
            - metric["scenario_distance_ft"]
        )
        material_results.append({
            "material": material,
            "pick_count": metric["pick_count"],
            "moved": metric["moved"],
            "baseline_distance_ft": round(
                metric["baseline_distance_ft"], 2
            ),
            "scenario_distance_ft": round(
                metric["scenario_distance_ft"], 2
            ),
            "travel_savings_ft": round(
                material_savings, 2
            ),
        })

    material_results.sort(
        key=lambda row: row["travel_savings_ft"],
        reverse=True,
    )

    result = {
        "event_count": len(events),
        "routed_pick_count": routed,
        "unrouted_pick_count": unrouted,
        "moved_event_count": moved_event_count,
        "materials_in_plan": len(overrides),

        "baseline_total_distance_ft": round(
            baseline_distance, 2
        ),
        "scenario_total_distance_ft": round(
            scenario_distance, 2
        ),
        "gross_travel_savings_ft": round(
            savings, 2
        ),
        "gross_distance_reduction_pct": round(
            100 * savings / baseline_distance,
            2,
        )
        if baseline_distance
        else 0,

        "baseline_travel_seconds": round(
            baseline_travel_seconds, 2
        ),
        "scenario_travel_seconds": round(
            scenario_travel_seconds, 2
        ),
        "baseline_work_seconds": round(
            baseline_work_seconds, 2
        ),
        "scenario_work_seconds": round(
            scenario_work_seconds, 2
        ),
        "work_time_reduction_pct": round(
            100
            * (
                baseline_work_seconds
                - scenario_work_seconds
            )
            / baseline_work_seconds,
            2,
        )
        if baseline_work_seconds
        else 0,

        "baseline_picks_per_labor_hour": round(
            routed
            / (baseline_work_seconds / 3600),
            2,
        )
        if baseline_work_seconds
        else 0,

        "scenario_picks_per_labor_hour": round(
            routed
            / (scenario_work_seconds / 3600),
            2,
        )
        if scenario_work_seconds
        else 0,

        "top_material_savings": material_results[:50],

        "note": (
            "Stage 16 reports gross graph travel savings. "
            "Use Stage 15 net_travel_savings_ft when including "
            "the configured replenishment penalty."
        ),
    }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
