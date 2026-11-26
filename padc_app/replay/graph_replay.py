from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass

import networkx as nx

from padc_app.domain.models import WarehouseEvent


@dataclass
class GraphReplayKPI:
    event_count: int
    routed_pick_count: int
    unrouted_pick_count: int
    total_distance_ft: float
    total_travel_seconds: float
    total_work_seconds: float
    average_distance_per_pick_ft: float
    picks_per_labor_hour: float
    unique_materials: int
    unique_source_bins: int
    by_storage_type: dict[str, int]
    by_zone: dict[str, int]
    top_source_bins: list[dict]
    unrouted_examples: list[dict]

    def to_dict(self):
        return asdict(self)


class GraphReplayEngine:
    """Replay LTAP pick events using shortest paths in the warehouse graph.

    The graph is treated as the spatial truth for travel. Shortest distances
    from SHIPPING::<warehouse> to every reachable graph node are computed once
    and cached, making replay of thousands of LTAP items fast.
    """

    def __init__(
        self,
        graph: nx.Graph,
        warehouse: str,
        *,
        walking_speed_ft_per_sec: float = 4.0,
        pick_handling_seconds: float = 12.0,
        confirmation_seconds: float = 4.0,
        trip_factor: float = 1.0,
    ):
        self.graph = graph
        self.warehouse = warehouse
        self.walking_speed_ft_per_sec = walking_speed_ft_per_sec
        self.pick_handling_seconds = pick_handling_seconds
        self.confirmation_seconds = confirmation_seconds
        self.trip_factor = trip_factor

        self.shipping_node = f"SHIPPING::{warehouse}"
        if self.shipping_node not in graph:
            raise KeyError(
                f"Shipping node not found in graph: {self.shipping_node}"
            )

        # Remove non-walkable edges from the routing view.
        self.routing_graph = nx.subgraph_view(
            graph,
            filter_edge=lambda source, target: bool(
                graph.edges[source, target].get("walkable", True)
            ),
        )

        # One Dijkstra calculation supports all replay events.
        self.distance_from_shipping = nx.single_source_dijkstra_path_length(
            self.routing_graph,
            self.shipping_node,
            weight="distance_ft",
        )

    def replay(self, events: list[WarehouseEvent]) -> GraphReplayKPI:
        total_distance = 0.0
        routed = 0
        unrouted = 0

        materials = set()
        source_bins = set()

        by_type = Counter()
        by_zone = Counter()
        bin_visits = Counter()
        bin_distance_total = Counter()
        unrouted_examples = []

        for event in events:
            if not event.material or not event.source_bin:
                continue

            node_id = (
                f"BIN::{self.warehouse}::"
                f"{event.source_type}::{event.source_bin}"
            )

            distance = self.distance_from_shipping.get(node_id)

            if distance is None:
                unrouted += 1
                if len(unrouted_examples) < 20:
                    unrouted_examples.append({
                        "transfer_order": event.transfer_order,
                        "item": event.item,
                        "material": event.material,
                        "source_type": event.source_type,
                        "source_bin": event.source_bin,
                        "node_id": node_id,
                    })
                continue

            adjusted_distance = float(distance) * self.trip_factor

            routed += 1
            total_distance += adjusted_distance
            materials.add(event.material)
            source_bins.add(
                f"{event.source_type}/{event.source_bin}"
            )

            by_type[event.source_type] += 1

            node = self.graph.nodes[node_id]
            zone = str(node.get("zone", "?"))
            by_zone[zone] += 1

            bin_key = f"{event.source_type}/{event.source_bin}"
            bin_visits[bin_key] += 1
            bin_distance_total[bin_key] += adjusted_distance

        travel_seconds = (
            total_distance / self.walking_speed_ft_per_sec
            if self.walking_speed_ft_per_sec
            else 0.0
        )

        handling_seconds = routed * (
            self.pick_handling_seconds
            + self.confirmation_seconds
        )

        total_work_seconds = travel_seconds + handling_seconds

        top_source_bins = []
        for bin_key, visits in bin_visits.most_common(25):
            top_source_bins.append({
                "source_bin": bin_key,
                "pick_count": visits,
                "total_distance_ft": round(
                    float(bin_distance_total[bin_key]), 2
                ),
                "average_distance_ft": round(
                    float(bin_distance_total[bin_key]) / visits, 2
                ),
            })

        return GraphReplayKPI(
            event_count=len(events),
            routed_pick_count=routed,
            unrouted_pick_count=unrouted,
            total_distance_ft=round(total_distance, 2),
            total_travel_seconds=round(travel_seconds, 2),
            total_work_seconds=round(total_work_seconds, 2),
            average_distance_per_pick_ft=round(
                total_distance / routed, 2
            ) if routed else 0.0,
            picks_per_labor_hour=round(
                routed / (total_work_seconds / 3600), 2
            ) if total_work_seconds else 0.0,
            unique_materials=len(materials),
            unique_source_bins=len(source_bins),
            by_storage_type=dict(by_type),
            by_zone=dict(by_zone),
            top_source_bins=top_source_bins,
            unrouted_examples=unrouted_examples,
        )
