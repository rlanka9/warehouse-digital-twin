from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import networkx as nx
import pandas as pd

from padc_app.domain.models import WarehouseEvent


@dataclass
class TravelHeatmapResult:
    bin_metrics: pd.DataFrame
    material_metrics: pd.DataFrame
    aisle_metrics: pd.DataFrame
    zone_metrics: pd.DataFrame
    storage_type_metrics: pd.DataFrame
    summary: dict


class TravelHeatmapAnalyzer:
    def __init__(self, graph: nx.Graph, warehouse: str, trip_factor: float = 1.0):
        self.graph = graph
        self.warehouse = warehouse
        self.trip_factor = trip_factor
        self.shipping_node = f"SHIPPING::{warehouse}"

        if self.shipping_node not in graph:
            raise KeyError(f"Shipping node not present: {self.shipping_node}")

        self.routing_graph = nx.subgraph_view(
            graph,
            filter_edge=lambda s, t: bool(graph.edges[s, t].get("walkable", True)),
        )
        self.distance_from_shipping = nx.single_source_dijkstra_path_length(
            self.routing_graph,
            self.shipping_node,
            weight="distance_ft",
        )

    def analyze(self, events: list[WarehouseEvent]) -> TravelHeatmapResult:
        bins = defaultdict(lambda: {"pick_count": 0, "travel_burden_ft": 0.0, "materials": set()})
        materials = defaultdict(lambda: {"pick_count": 0, "travel_burden_ft": 0.0, "source_bins": set(), "storage_types": set(), "zones": set()})
        aisles = defaultdict(lambda: {"pick_count": 0, "travel_burden_ft": 0.0, "source_bins": set(), "materials": set()})
        zones = defaultdict(lambda: {"pick_count": 0, "travel_burden_ft": 0.0, "source_bins": set(), "materials": set()})
        storage_types = defaultdict(lambda: {"pick_count": 0, "travel_burden_ft": 0.0, "source_bins": set(), "materials": set()})

        routed = 0
        unrouted = 0

        for event in events:
            if not event.material or not event.source_bin:
                continue

            node_id = f"BIN::{self.warehouse}::{event.source_type}::{event.source_bin}"
            distance = self.distance_from_shipping.get(node_id)
            if distance is None:
                unrouted += 1
                continue

            routed += 1
            route_distance = float(distance) * self.trip_factor
            attrs = self.graph.nodes[node_id]
            zone = str(attrs.get("zone", "?"))
            aisle = int(float(attrs.get("aisle", 0)))
            bin_key = f"{event.source_type}/{event.source_bin}"
            aisle_key = f"{zone}/{aisle:03d}"

            b = bins[bin_key]
            b["storage_type"] = event.source_type
            b["storage_bin"] = event.source_bin
            b["zone"] = zone
            b["aisle"] = aisle
            b["route_distance_ft"] = route_distance
            b["pick_count"] += 1
            b["travel_burden_ft"] += route_distance
            b["materials"].add(event.material)

            m = materials[event.material]
            m["pick_count"] += 1
            m["travel_burden_ft"] += route_distance
            m["source_bins"].add(bin_key)
            m["storage_types"].add(event.source_type)
            m["zones"].add(zone)

            a = aisles[aisle_key]
            a["zone"] = zone
            a["aisle"] = aisle
            a["pick_count"] += 1
            a["travel_burden_ft"] += route_distance
            a["source_bins"].add(bin_key)
            a["materials"].add(event.material)

            z = zones[zone]
            z["pick_count"] += 1
            z["travel_burden_ft"] += route_distance
            z["source_bins"].add(bin_key)
            z["materials"].add(event.material)

            s = storage_types[event.source_type]
            s["pick_count"] += 1
            s["travel_burden_ft"] += route_distance
            s["source_bins"].add(bin_key)
            s["materials"].add(event.material)

        bin_df = pd.DataFrame([{
            "source_bin": key,
            "storage_type": value["storage_type"],
            "storage_bin": value["storage_bin"],
            "zone": value["zone"],
            "aisle": value["aisle"],
            "pick_count": value["pick_count"],
            "route_distance_ft": round(value["route_distance_ft"], 2),
            "travel_burden_ft": round(value["travel_burden_ft"], 2),
            "unique_materials": len(value["materials"]),
        } for key, value in bins.items()])
        if not bin_df.empty:
            bin_df = bin_df.sort_values(["travel_burden_ft", "pick_count"], ascending=[False, False]).reset_index(drop=True)

        material_df = pd.DataFrame([{
            "material": key,
            "pick_count": value["pick_count"],
            "travel_burden_ft": round(value["travel_burden_ft"], 2),
            "average_distance_per_pick_ft": round(value["travel_burden_ft"] / value["pick_count"], 2) if value["pick_count"] else 0,
            "unique_source_bins": len(value["source_bins"]),
            "storage_types": ",".join(sorted(value["storage_types"])),
            "zones": ",".join(sorted(value["zones"])),
        } for key, value in materials.items()])
        if not material_df.empty:
            material_df = material_df.sort_values(["travel_burden_ft", "pick_count"], ascending=[False, False]).reset_index(drop=True)

        aisle_df = pd.DataFrame([{
            "aisle_key": key,
            "zone": value["zone"],
            "aisle": value["aisle"],
            "pick_count": value["pick_count"],
            "travel_burden_ft": round(value["travel_burden_ft"], 2),
            "average_distance_per_pick_ft": round(value["travel_burden_ft"] / value["pick_count"], 2) if value["pick_count"] else 0,
            "unique_source_bins": len(value["source_bins"]),
            "unique_materials": len(value["materials"]),
        } for key, value in aisles.items()])
        if not aisle_df.empty:
            aisle_df = aisle_df.sort_values(["travel_burden_ft", "pick_count"], ascending=[False, False]).reset_index(drop=True)

        zone_df = pd.DataFrame([{
            "zone": key,
            "pick_count": value["pick_count"],
            "travel_burden_ft": round(value["travel_burden_ft"], 2),
            "average_distance_per_pick_ft": round(value["travel_burden_ft"] / value["pick_count"], 2) if value["pick_count"] else 0,
            "unique_source_bins": len(value["source_bins"]),
            "unique_materials": len(value["materials"]),
        } for key, value in zones.items()])
        if not zone_df.empty:
            zone_df = zone_df.sort_values("travel_burden_ft", ascending=False).reset_index(drop=True)

        st_df = pd.DataFrame([{
            "storage_type": key,
            "pick_count": value["pick_count"],
            "travel_burden_ft": round(value["travel_burden_ft"], 2),
            "average_distance_per_pick_ft": round(value["travel_burden_ft"] / value["pick_count"], 2) if value["pick_count"] else 0,
            "unique_source_bins": len(value["source_bins"]),
            "unique_materials": len(value["materials"]),
        } for key, value in storage_types.items()])
        if not st_df.empty:
            st_df = st_df.sort_values("travel_burden_ft", ascending=False).reset_index(drop=True)

        total = float(bin_df["travel_burden_ft"].sum()) if not bin_df.empty else 0.0
        top10 = float(bin_df.head(10)["travel_burden_ft"].sum()) if not bin_df.empty else 0.0
        top50m = float(material_df.head(50)["travel_burden_ft"].sum()) if not material_df.empty else 0.0

        summary = {
            "routed_pick_count": routed,
            "unrouted_pick_count": unrouted,
            "total_travel_burden_ft": round(total, 2),
            "unique_bins": len(bin_df),
            "unique_materials": len(material_df),
            "unique_aisles": len(aisle_df),
            "unique_zones": len(zone_df),
            "top_10_bins_share_pct": round(100 * top10 / total, 2) if total else 0,
            "top_50_materials_share_pct": round(100 * top50m / total, 2) if total else 0,
            "top_bins": bin_df.head(20).to_dict("records") if not bin_df.empty else [],
            "top_materials": material_df.head(20).to_dict("records") if not material_df.empty else [],
            "top_aisles": aisle_df.head(20).to_dict("records") if not aisle_df.empty else [],
            "zones": zone_df.to_dict("records") if not zone_df.empty else [],
            "storage_types": st_df.to_dict("records") if not st_df.empty else [],
        }

        return TravelHeatmapResult(bin_df, material_df, aisle_df, zone_df, st_df, summary)


def export_heatmap(result: TravelHeatmapResult, output_dir: str | Path):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "bin_metrics": output / "travel_by_bin.csv",
        "material_metrics": output / "travel_by_material.csv",
        "aisle_metrics": output / "travel_by_aisle.csv",
        "zone_metrics": output / "travel_by_zone.csv",
        "storage_type_metrics": output / "travel_by_storage_type.csv",
        "summary": output / "travel_heatmap_summary.json",
    }
    result.bin_metrics.to_csv(paths["bin_metrics"], index=False)
    result.material_metrics.to_csv(paths["material_metrics"], index=False)
    result.aisle_metrics.to_csv(paths["aisle_metrics"], index=False)
    result.zone_metrics.to_csv(paths["zone_metrics"], index=False)
    result.storage_type_metrics.to_csv(paths["storage_type_metrics"], index=False)

    import json
    paths["summary"].write_text(json.dumps(result.summary, indent=2), encoding="utf-8")
    return paths
