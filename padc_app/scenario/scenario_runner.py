from __future__ import annotations

import copy, json, math, random
from pathlib import Path
from typing import Any
import networkx as nx

from padc_app.domain.models import WarehouseEvent
from padc_app.optimization.slotting_optimizer import plan_overrides
from padc_app.replay.graph_replay import GraphReplayEngine
from padc_app.scenario.scenario_model import Scenario, scenario_summary
from padc_app.simulation.order_path_simulator import OrderPathSimulator


class ScenarioExecutionError(RuntimeError):
    pass


def _scale_events(events, multiplier, seed):
    if multiplier <= 0:
        raise ScenarioExecutionError("Demand multiplier must be > 0.")
    if math.isclose(multiplier, 1.0):
        return list(events)

    rng = random.Random(seed)

    if multiplier < 1.0:
        n = max(int(round(len(events) * multiplier)), 1)
        idx = sorted(rng.sample(range(len(events)), min(n, len(events))))
        return [events[i] for i in idx]

    whole = int(math.floor(multiplier))
    frac = multiplier - whole
    out = []
    for _ in range(whole):
        out.extend(copy.copy(e) for e in events)

    if frac > 0:
        n = int(round(len(events) * frac))
        idx = rng.sample(range(len(events)), min(n, len(events)))
        out.extend(copy.copy(events[i]) for i in idx)

    return out


def _load_overrides(scenario, project_root=None):
    if scenario.slotting.mode == "current" or not scenario.slotting.plan_path:
        return {}, None

    path = Path(scenario.slotting.plan_path)
    if not path.is_absolute() and project_root:
        path = Path(project_root) / path

    if not path.exists():
        raise ScenarioExecutionError(f"Slotting plan not found: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    return plan_overrides(payload), str(path)


def _graph_replay(graph, scenario, events):
    engine = GraphReplayEngine(
        graph,
        scenario.scenario.warehouse,
        walking_speed_ft_per_sec=scenario.travel.walking_speed_ft_per_sec,
        pick_handling_seconds=12.0,
        confirmation_seconds=4.0,
        trip_factor=scenario.travel.trip_factor,
    )
    r = engine.replay(events).to_dict()
    return {
        "simulation_type": "graph_pick_replay",
        "event_count": r["event_count"],
        "routed_pick_count": r["routed_pick_count"],
        "unrouted_pick_count": r["unrouted_pick_count"],
        "total_distance_ft": r["total_distance_ft"],
        "average_distance_per_pick_ft": r["average_distance_per_pick_ft"],
        "total_travel_seconds": r["total_travel_seconds"],
        "total_work_seconds": r["total_work_seconds"],
        "picks_per_labor_hour": r["picks_per_labor_hour"],
        "unique_materials": r["unique_materials"],
        "unique_source_bins": r["unique_source_bins"],
        "by_storage_type": r["by_storage_type"],
        "by_zone": r["by_zone"],
    }


def _multi_stop(graph, scenario, events, overrides):
    strategy = scenario.picking.strategy
    group_mode = "picker_window" if strategy in {"batch", "cluster"} else "transfer_order"

    simulator = OrderPathSimulator(
        graph,
        scenario.scenario.warehouse,
        trip_factor=scenario.travel.trip_factor,
    )

    rows, s = simulator.simulate(
        events,
        group_mode=group_mode,
        picker_window_minutes=scenario.picking.picker_window_minutes,
        overrides=overrides,
    )

    return {
        "simulation_type": "multi_stop_route_replay",
        "group_mode": group_mode,
        "groups_total": s["groups_total"],
        "groups_routed": s["groups_routed"],
        "groups_skipped": s["groups_skipped"],
        "multi_stop_groups": s["multi_stop_groups"],
        "average_stops_per_group": s["average_stops_per_group"],
        "total_distance_ft": s["optimized_total_distance_ft"],
        "reference_distance_ft": s["baseline_total_distance_ft"],
        "route_savings_ft": s["distance_savings_ft"],
        "route_savings_pct": s["distance_reduction_pct"],
        "routing_engine": s.get("routing_engine", "warehouse_graph"),
    }


def run_scenario(scenario: Scenario, graph: nx.Graph, events, project_root=None):
    warnings = []
    scaled = _scale_events(
        events,
        scenario.demand.multiplier,
        scenario.simulation.random_seed,
    )

    overrides, plan_path = _load_overrides(scenario, project_root)
    strategy = scenario.picking.strategy

    if strategy in {"current", "discrete_order"}:
        if overrides:
            kpis = _multi_stop(graph, scenario, scaled, overrides)
            warnings.append(
                "Slotting plan active: multi-stop engine used so virtual material locations can be applied."
            )
        else:
            kpis = _graph_replay(graph, scenario, scaled)

    elif strategy in {"batch", "cluster"}:
        kpis = _multi_stop(graph, scenario, scaled, overrides)
        warnings.append(
            f"{strategy} currently uses picker-window grouping as a proxy until actual grouping rules are validated."
        )

    elif strategy in {"zone", "wave"}:
        raise ScenarioExecutionError(
            f"Picking strategy '{strategy}' is defined but its execution engine is not implemented yet."
        )
    else:
        raise ScenarioExecutionError(f"Unsupported picking strategy: {strategy}")

    if scenario.resources.pickers is not None:
        warnings.append("Picker count is captured but not yet a constrained simulation resource.")
    if scenario.travel.congestion_enabled:
        warnings.append("Congestion is enabled in YAML but dynamic congestion penalties are not yet applied.")
    if scenario.replenishment.enabled:
        warnings.append("Replenishment is enabled in YAML but not yet coupled into the Stage 24 execution clock.")

    meta = scenario_summary(scenario)

    return {
        "scenario": meta,
        "execution": {
            "status": "COMPLETED",
            "base_historical_event_count": len(events),
            "scaled_event_count": len(scaled),
            "demand_multiplier": scenario.demand.multiplier,
            "slotting_plan_path": plan_path,
            "slotting_material_overrides": len(overrides),
        },
        "kpis": kpis,
        "warnings": meta.get("warnings", []) + warnings,
    }
