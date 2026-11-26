from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from statistics import median
from typing import Iterable

import networkx as nx

from padc_app.domain.models import Quant, StorageBin, WarehouseEvent


@dataclass
class SlottingRecommendation:
    rank: int
    material: str
    dominant_source_type: str
    current_source_bins: int
    pick_count: int
    total_pick_quantity: float
    demand_days: int
    avg_daily_pick_qty: float
    proposed_forward_qty: float
    estimated_unit_weight: float | None
    estimated_forward_weight: float | None

    target_storage_type: str
    target_storage_bin: str
    target_zone: str
    target_aisle: int

    current_travel_burden_ft: float
    target_route_distance_ft: float
    target_travel_burden_ft: float
    gross_travel_savings_ft: float
    replenishment_penalty_ft: float
    net_travel_savings_ft: float
    savings_pct: float

    target_bin_empty: bool
    target_max_weight: float
    target_occupied_weight: float
    capacity_status: str
    multi_storage_type_material: bool

    def to_dict(self):
        return asdict(self)


@dataclass
class SlottingPlan:
    recommendations: list[SlottingRecommendation]
    summary: dict

    def to_dict(self):
        return {
            "summary": self.summary,
            "recommendations": [
                recommendation.to_dict()
                for recommendation in self.recommendations
            ],
        }


class ConstraintSlottingOptimizer:
    """Greedy, constraint-aware slotting optimizer.

    It does not change SAP. It creates a virtual forward-slotting plan.

    Current constraints:
      * target storage type must be compatible with dominant source type
      * target bin must be routable
      * target bin must not be blocked
      * target bin must be empty when `empty_bins_only=True`
      * target weight capacity is checked when both unit weight and max weight
        are available
      * one target bin is assigned to at most one material
      * a move must produce positive net travel savings

    Missing dimensions/cube data are explicitly reported rather than guessed.
    """

    def __init__(
        self,
        graph: nx.Graph,
        warehouse: str,
        bins: list[StorageBin],
        quants: list[Quant],
        config: dict,
        *,
        trip_factor: float = 1.0,
        forward_days_supply: float = 2.0,
        empty_bins_only: bool = True,
        allow_unknown_capacity: bool = True,
    ):
        self.graph = graph
        self.warehouse = warehouse
        self.bins = bins
        self.quants = quants
        self.config = config
        self.trip_factor = trip_factor
        self.forward_days_supply = forward_days_supply
        self.empty_bins_only = empty_bins_only
        self.allow_unknown_capacity = allow_unknown_capacity

        self.shipping_node = f"SHIPPING::{warehouse}"
        if self.shipping_node not in graph:
            raise KeyError(f"Shipping node not found: {self.shipping_node}")

        self.routing_graph = nx.subgraph_view(
            graph,
            filter_edge=lambda s, t: bool(
                graph.edges[s, t].get("walkable", True)
            ),
        )
        self.distance_from_shipping = nx.single_source_dijkstra_path_length(
            self.routing_graph,
            self.shipping_node,
            weight="distance_ft",
        )

        self.bin_master = {
            (b.storage_type, b.storage_bin): b
            for b in bins
        }

        self.quant_by_bin = defaultdict(list)
        self.quant_by_material = defaultdict(list)

        for q in quants:
            self.quant_by_bin[(q.storage_type, q.storage_bin)].append(q)
            if q.material:
                self.quant_by_material[q.material].append(q)

        slotting = config.get("slotting", {})
        raw_compatibility = slotting.get(
            "storage_type_compatibility",
            {},
        )

        self.compatibility = {
            str(source): [str(target) for target in targets]
            for source, targets in raw_compatibility.items()
        }

        self.allowed_source_types = set(
            str(value)
            for value in slotting.get("allowed_source_types", [])
        )
        self.eligible_target_types = set(
            str(value)
            for value in slotting.get("eligible_target_types", [])
        )
        self.minimum_picks = int(
            slotting.get("minimum_picks", 2)
        )
        self.replenishment_penalty_ft_per_pick = float(
            slotting.get("replenishment_penalty_ft_per_pick", 8)
        )

    def _node_id(self, storage_type: str, storage_bin: str) -> str:
        return (
            f"BIN::{self.warehouse}::"
            f"{storage_type}::{storage_bin}"
        )

    def _route_distance(
        self,
        storage_type: str,
        storage_bin: str,
    ) -> float | None:
        node_id = self._node_id(storage_type, storage_bin)
        distance = self.distance_from_shipping.get(node_id)
        if distance is None:
            return None
        return float(distance) * self.trip_factor

    def _unit_weight(self, material: str) -> float | None:
        estimates = []

        for quant in self.quant_by_material.get(material, []):
            quantity = (
                quant.available_stock
                if quant.available_stock > 0
                else quant.total_stock
            )
            if quantity > 0 and quant.weight > 0:
                estimates.append(quant.weight / quantity)

        if not estimates:
            return None

        return float(median(estimates))

    def _capacity_status(
        self,
        target: StorageBin,
        estimated_weight: float | None,
    ) -> tuple[bool, str]:
        if target.is_blocked:
            return False, "BLOCKED"

        if estimated_weight is None:
            if self.allow_unknown_capacity:
                return True, "UNKNOWN_MATERIAL_WEIGHT"
            return False, "UNKNOWN_MATERIAL_WEIGHT"

        if target.max_weight <= 0:
            if self.allow_unknown_capacity:
                return True, "UNKNOWN_BIN_MAX_WEIGHT"
            return False, "UNKNOWN_BIN_MAX_WEIGHT"

        available_weight = max(
            target.max_weight - target.occupied_weight,
            0,
        )

        if estimated_weight <= available_weight:
            return True, "WEIGHT_OK"

        return False, "INSUFFICIENT_WEIGHT_CAPACITY"

    def _candidate_bins(
        self,
        dominant_source_type: str,
        estimated_forward_weight: float | None,
    ):
        compatible = self.compatibility.get(
            dominant_source_type,
            [dominant_source_type],
        )

        candidates = []

        for target_type in compatible:
            if (
                self.eligible_target_types
                and target_type not in self.eligible_target_types
            ):
                continue

            for (storage_type, storage_bin), bin_master in self.bin_master.items():
                if storage_type != target_type:
                    continue

                if self.empty_bins_only and self.quant_by_bin.get(
                    (storage_type, storage_bin)
                ):
                    continue

                distance = self._route_distance(
                    storage_type,
                    storage_bin,
                )
                if distance is None:
                    continue

                capacity_ok, capacity_status = self._capacity_status(
                    bin_master,
                    estimated_forward_weight,
                )

                if not capacity_ok:
                    continue

                graph_node = self.graph.nodes[
                    self._node_id(storage_type, storage_bin)
                ]

                candidates.append({
                    "storage_type": storage_type,
                    "storage_bin": storage_bin,
                    "distance_ft": distance,
                    "zone": str(graph_node.get("zone", "?")),
                    "aisle": int(float(graph_node.get("aisle", 0))),
                    "bin_master": bin_master,
                    "capacity_status": capacity_status,
                })

        candidates.sort(
            key=lambda item: (
                item["distance_ft"],
                item["storage_type"],
                item["storage_bin"],
            )
        )

        return candidates

    @staticmethod
    def _event_date(event: WarehouseEvent) -> date | None:
        if event.timestamp is None:
            return None
        return event.timestamp.date()

    def optimize(
        self,
        events: list[WarehouseEvent],
        *,
        max_moves: int = 50,
    ) -> SlottingPlan:
        material_events = defaultdict(list)

        for event in events:
            if not event.material or not event.source_bin:
                continue

            if (
                self.allowed_source_types
                and event.source_type not in self.allowed_source_types
            ):
                continue

            material_events[event.material].append(event)

        material_candidates = []

        for material, rows in material_events.items():
            pick_count = len(rows)

            if pick_count < self.minimum_picks:
                continue

            source_type_counts = Counter(
                row.source_type for row in rows
            )
            dominant_source_type, _ = source_type_counts.most_common(1)[0]

            current_burden = 0.0
            routed_pick_count = 0
            source_bins = set()
            dates = []
            total_pick_quantity = 0.0

            for row in rows:
                distance = self._route_distance(
                    row.source_type,
                    row.source_bin,
                )

                if distance is None:
                    continue

                routed_pick_count += 1
                current_burden += distance
                source_bins.add(
                    (row.source_type, row.source_bin)
                )

                if row.quantity > 0:
                    total_pick_quantity += float(row.quantity)

                event_date = self._event_date(row)
                if event_date:
                    dates.append(event_date)

            if not routed_pick_count:
                continue

            if dates:
                demand_days = max(
                    (max(dates) - min(dates)).days + 1,
                    1,
                )
            else:
                demand_days = 1

            avg_daily_qty = (
                total_pick_quantity / demand_days
                if demand_days
                else total_pick_quantity
            )

            proposed_forward_qty = max(
                avg_daily_qty * self.forward_days_supply,
                1.0,
            )

            unit_weight = self._unit_weight(material)
            estimated_forward_weight = (
                unit_weight * proposed_forward_qty
                if unit_weight is not None
                else None
            )

            material_candidates.append({
                "material": material,
                "rows": rows,
                "pick_count": routed_pick_count,
                "dominant_source_type": dominant_source_type,
                "source_types": set(source_type_counts),
                "source_bins": source_bins,
                "current_burden": current_burden,
                "total_pick_quantity": total_pick_quantity,
                "demand_days": demand_days,
                "avg_daily_qty": avg_daily_qty,
                "proposed_forward_qty": proposed_forward_qty,
                "unit_weight": unit_weight,
                "estimated_forward_weight": estimated_forward_weight,
            })

        # Optimize high current burden first.
        material_candidates.sort(
            key=lambda item: item["current_burden"],
            reverse=True,
        )

        used_targets = set()
        provisional = []

        for material_data in material_candidates:
            candidate_bins = self._candidate_bins(
                material_data["dominant_source_type"],
                material_data["estimated_forward_weight"],
            )

            best = None

            for candidate in candidate_bins:
                target_key = (
                    candidate["storage_type"],
                    candidate["storage_bin"],
                )

                if target_key in used_targets:
                    continue

                target_burden = (
                    candidate["distance_ft"]
                    * material_data["pick_count"]
                )

                gross_savings = (
                    material_data["current_burden"]
                    - target_burden
                )

                replenishment_penalty = (
                    self.replenishment_penalty_ft_per_pick
                    * material_data["pick_count"]
                )

                net_savings = (
                    gross_savings - replenishment_penalty
                )

                if net_savings <= 0:
                    continue

                if best is None or net_savings > best["net_savings"]:
                    best = {
                        "candidate": candidate,
                        "target_burden": target_burden,
                        "gross_savings": gross_savings,
                        "replenishment_penalty": replenishment_penalty,
                        "net_savings": net_savings,
                    }

            if best is None:
                continue

            candidate = best["candidate"]
            used_targets.add(
                (
                    candidate["storage_type"],
                    candidate["storage_bin"],
                )
            )

            savings_pct = (
                100
                * best["net_savings"]
                / material_data["current_burden"]
                if material_data["current_burden"]
                else 0
            )

            target_master = candidate["bin_master"]

            provisional.append(
                SlottingRecommendation(
                    rank=0,
                    material=material_data["material"],
                    dominant_source_type=material_data["dominant_source_type"],
                    current_source_bins=len(material_data["source_bins"]),
                    pick_count=material_data["pick_count"],
                    total_pick_quantity=round(
                        material_data["total_pick_quantity"], 3
                    ),
                    demand_days=material_data["demand_days"],
                    avg_daily_pick_qty=round(
                        material_data["avg_daily_qty"], 3
                    ),
                    proposed_forward_qty=round(
                        material_data["proposed_forward_qty"], 3
                    ),
                    estimated_unit_weight=(
                        round(material_data["unit_weight"], 6)
                        if material_data["unit_weight"] is not None
                        else None
                    ),
                    estimated_forward_weight=(
                        round(
                            material_data["estimated_forward_weight"],
                            3,
                        )
                        if material_data["estimated_forward_weight"]
                        is not None
                        else None
                    ),
                    target_storage_type=candidate["storage_type"],
                    target_storage_bin=candidate["storage_bin"],
                    target_zone=candidate["zone"],
                    target_aisle=candidate["aisle"],
                    current_travel_burden_ft=round(
                        material_data["current_burden"], 2
                    ),
                    target_route_distance_ft=round(
                        candidate["distance_ft"], 2
                    ),
                    target_travel_burden_ft=round(
                        best["target_burden"], 2
                    ),
                    gross_travel_savings_ft=round(
                        best["gross_savings"], 2
                    ),
                    replenishment_penalty_ft=round(
                        best["replenishment_penalty"], 2
                    ),
                    net_travel_savings_ft=round(
                        best["net_savings"], 2
                    ),
                    savings_pct=round(savings_pct, 2),
                    target_bin_empty=not bool(
                        self.quant_by_bin.get(
                            (
                                candidate["storage_type"],
                                candidate["storage_bin"],
                            )
                        )
                    ),
                    target_max_weight=float(
                        target_master.max_weight
                    ),
                    target_occupied_weight=float(
                        target_master.occupied_weight
                    ),
                    capacity_status=candidate["capacity_status"],
                    multi_storage_type_material=(
                        len(material_data["source_types"]) > 1
                    ),
                )
            )

        provisional.sort(
            key=lambda recommendation: (
                recommendation.net_travel_savings_ft,
                recommendation.pick_count,
            ),
            reverse=True,
        )

        recommendations = provisional[:max_moves]

        for index, recommendation in enumerate(
            recommendations,
            start=1,
        ):
            recommendation.rank = index

        total_current_burden = sum(
            recommendation.current_travel_burden_ft
            for recommendation in recommendations
        )

        total_net_savings = sum(
            recommendation.net_travel_savings_ft
            for recommendation in recommendations
        )

        summary = {
            "warehouse": self.warehouse,
            "input_pick_events": len(events),
            "materials_considered": len(material_candidates),
            "recommended_moves": len(recommendations),
            "max_moves": max_moves,
            "empty_bins_only": self.empty_bins_only,
            "forward_days_supply": self.forward_days_supply,
            "trip_factor": self.trip_factor,
            "selected_material_current_burden_ft": round(
                total_current_burden,
                2,
            ),
            "estimated_net_travel_savings_ft": round(
                total_net_savings,
                2,
            ),
            "estimated_selected_material_savings_pct": round(
                100 * total_net_savings / total_current_burden,
                2,
            )
            if total_current_burden
            else 0,
            "constraint_notes": [
                "Storage-type compatibility is enforced from padc.yaml.",
                "Blocked target bins are excluded.",
                "Target bins are empty when empty_bins_only=true.",
                "Weight capacity is checked when material unit weight and bin maximum weight are available.",
                "Cube/dimension fit is not checked because material/bin dimensions are not yet available.",
                "Recommendations are virtual only; no SAP data is changed.",
            ],
        }

        return SlottingPlan(
            recommendations=recommendations,
            summary=summary,
        )


def plan_overrides(
    plan: SlottingPlan | dict,
) -> dict[str, tuple[str, str]]:
    if isinstance(plan, SlottingPlan):
        recommendations = plan.recommendations
        return {
            item.material: (
                item.target_storage_type,
                item.target_storage_bin,
            )
            for item in recommendations
        }

    raw = plan.get("recommendations", [])
    return {
        str(item["material"]): (
            str(item["target_storage_type"]),
            str(item["target_storage_bin"]),
        )
        for item in raw
    }
