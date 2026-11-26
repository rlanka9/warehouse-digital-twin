from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

import networkx as nx

from padc_app.domain.models import WarehouseEvent


class OrderPathSimulator:
    """Fast multi-stop route simulation on a compressed warehouse backbone.

    The full graph contains ~35k bin nodes, but every bin is a leaf connected
    to exactly one aisle. Repeated shortest-path calls across the full graph
    are therefore unnecessary.

    This simulator:
      1. Builds a small backbone containing SHIPPING / ZONE / AISLE nodes only.
      2. Records each BIN's aisle-access node and access distance.
      3. Computes exact bin-to-bin distance as:
         bin A access + backbone distance + bin B access.
      4. Uses nearest-neighbor followed by bounded 2-opt.

    For the current graph topology this preserves route distance while making
    Stage 19 dramatically faster.
    """

    def __init__(
        self,
        graph: nx.Graph,
        warehouse: str,
        *,
        trip_factor: float = 1.0,
        max_two_opt_passes: int = 3,
        max_two_opt_stops: int = 40,
    ):
        self.graph = graph
        self.warehouse = warehouse
        self.trip_factor = trip_factor
        self.max_two_opt_passes = max_two_opt_passes
        self.max_two_opt_stops = max_two_opt_stops

        self.shipping = f"SHIPPING::{warehouse}"
        if self.shipping not in graph:
            raise KeyError(
                f"Shipping node not present in graph: {self.shipping}"
            )

        # Walkable non-bin infrastructure only.
        backbone_nodes = [
            node
            for node, attrs in graph.nodes(data=True)
            if attrs.get("node_type") in {"SHIPPING", "ZONE", "AISLE"}
        ]

        self.backbone = nx.Graph()
        self.backbone.add_nodes_from(
            (node, dict(graph.nodes[node]))
            for node in backbone_nodes
        )

        backbone_set = set(backbone_nodes)

        for left, right, attrs in graph.edges(data=True):
            if left not in backbone_set or right not in backbone_set:
                continue
            if not bool(attrs.get("walkable", True)):
                continue
            self.backbone.add_edge(
                left,
                right,
                **dict(attrs),
            )

        # BIN -> (AISLE access node, access distance)
        self.bin_access: dict[str, tuple[str, float]] = {}

        for node, attrs in graph.nodes(data=True):
            if attrs.get("node_type") != "BIN":
                continue

            access_candidates = []

            for neighbor in graph.neighbors(node):
                edge = graph.edges[node, neighbor]

                if not bool(edge.get("walkable", True)):
                    continue

                neighbor_type = graph.nodes[neighbor].get(
                    "node_type"
                )

                if neighbor_type == "AISLE":
                    access_candidates.append(
                        (
                            neighbor,
                            float(
                                edge.get(
                                    "distance_ft",
                                    0,
                                )
                            ),
                        )
                    )

            if access_candidates:
                self.bin_access[node] = min(
                    access_candidates,
                    key=lambda item: item[1],
                )

        # Pre-compute all backbone shortest distances once.
        # The backbone is tiny compared with the full graph.
        self.backbone_distances = {
            source: distances
            for source, distances in nx.all_pairs_dijkstra_path_length(
                self.backbone,
                weight="distance_ft",
            )
        }

    def _resolve_location(
        self,
        node: str,
    ) -> tuple[str, float]:
        """Return backbone node and access distance."""
        if node == self.shipping:
            return self.shipping, 0.0

        if node in self.bin_access:
            return self.bin_access[node]

        if node in self.backbone:
            return node, 0.0

        raise nx.NodeNotFound(node)

    @lru_cache(maxsize=250000)
    def distance(
        self,
        left: str,
        right: str,
    ) -> float:
        if left == right:
            return 0.0

        left_backbone, left_access = self._resolve_location(
            left
        )
        right_backbone, right_access = self._resolve_location(
            right
        )

        if left_backbone == right_backbone:
            backbone_distance = 0.0
        else:
            backbone_distance = (
                self.backbone_distances
                .get(left_backbone, {})
                .get(right_backbone)
            )

            if backbone_distance is None:
                raise nx.NetworkXNoPath(
                    f"No path between {left} and {right}"
                )

        return (
            left_access
            + float(backbone_distance)
            + right_access
        )

    def _route_distance(
        self,
        route: list[str],
    ) -> float:
        return sum(
            self.distance(left, right)
            for left, right in zip(
                route,
                route[1:],
            )
        )

    def _nearest_neighbor(
        self,
        nodes: list[str],
    ) -> list[str]:
        # Preserve uniqueness.
        remaining = set(nodes)
        route = [self.shipping]
        current = self.shipping

        while remaining:
            next_node = min(
                remaining,
                key=lambda node: self.distance(
                    current,
                    node,
                ),
            )
            route.append(next_node)
            remaining.remove(next_node)
            current = next_node

        route.append(self.shipping)
        return route

    def _two_opt(
        self,
        route: list[str],
    ) -> list[str]:
        # Very large picker windows can make exhaustive 2-opt expensive.
        # Nearest-neighbor is retained for those windows.
        stop_count = max(len(route) - 2, 0)

        if stop_count < 3:
            return route

        if stop_count > self.max_two_opt_stops:
            return route

        best = route[:]
        best_distance = self._route_distance(best)

        for _ in range(self.max_two_opt_passes):
            improved = False

            for i in range(1, len(best) - 2):
                for j in range(i + 1, len(best) - 1):
                    # 2-opt delta calculation: only two edges change.
                    a = best[i - 1]
                    b = best[i]
                    c = best[j]
                    d = best[j + 1]

                    old_cost = (
                        self.distance(a, b)
                        + self.distance(c, d)
                    )

                    new_cost = (
                        self.distance(a, c)
                        + self.distance(b, d)
                    )

                    if new_cost + 0.001 < old_cost:
                        best[i:j + 1] = reversed(
                            best[i:j + 1]
                        )
                        best_distance += (
                            new_cost - old_cost
                        )
                        improved = True

            if not improved:
                break

        return best

    def simulate(
        self,
        events: list[WarehouseEvent],
        *,
        group_mode: str = "transfer_order",
        picker_window_minutes: int = 30,
        overrides: dict[str, tuple[str, str]] | None = None,
    ):
        overrides = overrides or {}
        groups = defaultdict(list)

        for event in events:
            if not event.material or not event.source_bin:
                continue

            if group_mode == "transfer_order":
                key = event.transfer_order

            elif group_mode == "picker_window":
                if event.timestamp is None:
                    continue

                bucket = int(
                    event.timestamp.timestamp()
                    // (picker_window_minutes * 60)
                )

                key = f"{event.user}|{bucket}"

            else:
                raise ValueError(
                    "group_mode must be "
                    "'transfer_order' or 'picker_window'"
                )

            groups[key].append(event)

        results = []
        total_baseline = 0.0
        total_optimized = 0.0
        routed_groups = 0
        skipped_groups = 0
        large_groups_without_two_opt = 0

        for key, rows in groups.items():
            baseline_nodes = []
            optimized_nodes = []

            valid = True

            for event in rows:
                baseline = (
                    f"BIN::{self.warehouse}::"
                    f"{event.source_type}::"
                    f"{event.source_bin}"
                )

                if baseline not in self.bin_access:
                    valid = False
                    break

                baseline_nodes.append(baseline)

                target = overrides.get(event.material)

                if target:
                    target_type, target_bin = target

                    optimized = (
                        f"BIN::{self.warehouse}::"
                        f"{target_type}::{target_bin}"
                    )
                else:
                    optimized = baseline

                if optimized not in self.bin_access:
                    optimized = baseline

                optimized_nodes.append(optimized)

            if not valid:
                skipped_groups += 1
                continue

            # Same bin only needs one physical stop.
            baseline_nodes = list(
                dict.fromkeys(baseline_nodes)
            )
            optimized_nodes = list(
                dict.fromkeys(optimized_nodes)
            )

            baseline_initial = self._nearest_neighbor(
                baseline_nodes
            )
            optimized_initial = self._nearest_neighbor(
                optimized_nodes
            )

            if (
                len(baseline_nodes)
                > self.max_two_opt_stops
            ):
                large_groups_without_two_opt += 1

            baseline_route = self._two_opt(
                baseline_initial
            )
            optimized_route = self._two_opt(
                optimized_initial
            )

            baseline_distance = (
                self._route_distance(
                    baseline_route
                )
                * self.trip_factor
            )

            optimized_distance = (
                self._route_distance(
                    optimized_route
                )
                * self.trip_factor
            )

            routed_groups += 1
            total_baseline += baseline_distance
            total_optimized += optimized_distance

            results.append({
                "group_id": key,
                "line_count": len(rows),
                "unique_baseline_stops": len(
                    baseline_nodes
                ),
                "unique_optimized_stops": len(
                    optimized_nodes
                ),
                "baseline_distance_ft": round(
                    baseline_distance,
                    2,
                ),
                "optimized_distance_ft": round(
                    optimized_distance,
                    2,
                ),
                "distance_savings_ft": round(
                    baseline_distance
                    - optimized_distance,
                    2,
                ),
                "two_opt_applied": (
                    len(baseline_nodes)
                    <= self.max_two_opt_stops
                ),
            })

        results.sort(
            key=lambda row: row[
                "distance_savings_ft"
            ],
            reverse=True,
        )

        savings = (
            total_baseline
            - total_optimized
        )

        summary = {
            "group_mode": group_mode,
            "picker_window_minutes": (
                picker_window_minutes
                if group_mode == "picker_window"
                else None
            ),
            "groups_total": len(groups),
            "groups_routed": routed_groups,
            "groups_skipped": skipped_groups,
            "baseline_total_distance_ft": round(
                total_baseline,
                2,
            ),
            "optimized_total_distance_ft": round(
                total_optimized,
                2,
            ),
            "distance_savings_ft": round(
                savings,
                2,
            ),
            "distance_reduction_pct": round(
                100
                * savings
                / total_baseline,
                2,
            )
            if total_baseline
            else 0,
            "multi_stop_groups": sum(
                1
                for row in results
                if row[
                    "unique_baseline_stops"
                ]
                > 1
            ),
            "average_stops_per_group": round(
                sum(
                    row[
                        "unique_baseline_stops"
                    ]
                    for row in results
                )
                / len(results),
                2,
            )
            if results
            else 0,
            "max_two_opt_stops": (
                self.max_two_opt_stops
            ),
            "large_groups_without_two_opt": (
                large_groups_without_two_opt
            ),
            "routing_engine": (
                "compressed_shipping_zone_aisle_backbone"
            ),
            "backbone_nodes": (
                self.backbone.number_of_nodes()
            ),
            "backbone_edges": (
                self.backbone.number_of_edges()
            ),
            "bin_access_nodes": len(
                self.bin_access
            ),
        }

        return results, summary
