from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

import networkx as nx
import pandas as pd

from padc_app.domain.models import StorageBin
from padc_app.spatial.bin_parser import parse_bin_name


@dataclass(frozen=True)
class ParsedBinAddress:
    warehouse: str
    storage_type: str
    storage_bin: str
    storage_section: str
    picking_area: str
    zone: str
    aisle: int
    bay: int
    level: int
    x: float
    y: float
    z: float
    coordinate_source: str
    is_blocked: bool


@dataclass(frozen=True)
class GraphBuildParameters:
    aisle_spacing_ft: float = 12.0
    bay_spacing_ft: float = 4.0
    level_spacing_ft: float = 2.0
    zone_gap_ft: float = 100.0
    zone_entry_offset_ft: float = 20.0
    connect_adjacent_aisles: bool = True
    exclude_blocked_bins_from_routing: bool = True
    zone_distance_ft: dict[str, float] = field(default_factory=dict)
    default_zone_distance_ft: float = 200.0


@dataclass
class WarehouseGraphResult:
    graph: nx.Graph
    parsed_bins: list[ParsedBinAddress]
    summary: dict


def _zone_order(zones: Iterable[str]) -> dict[str, int]:
    preferred = ["E", "W", "P", "R", "C", "L", "H", "?"]
    discovered = sorted(set(zones))
    ordered = [z for z in preferred if z in discovered]
    ordered.extend(z for z in discovered if z not in ordered)
    return {z: i for i, z in enumerate(ordered)}


def parse_storage_bins(bins: list[StorageBin], p: GraphBuildParameters):
    zone_positions = _zone_order([(b.zone or b.storage_bin[:1] or "?").upper() for b in bins])
    out = []
    for b in bins:
        a = parse_bin_name(b.storage_bin, b.zone)
        has_xyz = any(abs(v) > 0 for v in (b.x, b.y, b.z))
        if has_xyz:
            x, y, z = float(b.x), float(b.y), float(b.z)
            source = "SAP_LAGP"
        else:
            zone_offset = zone_positions.get(a.zone, len(zone_positions)) * p.zone_gap_ft
            x = zone_offset + p.zone_entry_offset_ft + max(a.aisle - 1, 0) * p.aisle_spacing_ft
            y = max(a.bay - 1, 0) * p.bay_spacing_ft
            z = max(a.level - 1, 0) * p.level_spacing_ft
            source = "DERIVED_FROM_BIN_NAME"
        out.append(ParsedBinAddress(
            b.warehouse, b.storage_type, b.storage_bin, b.storage_section,
            b.picking_area, a.zone, a.aisle, a.bay, a.level,
            round(x, 3), round(y, 3), round(z, 3), source, b.is_blocked
        ))
    return out


def _bin_id(a): return f"BIN::{a.warehouse}::{a.storage_type}::{a.storage_bin}"
def _aisle_id(w,z,a): return f"AISLE::{w}::{z}::{a:03d}"
def _zone_id(w,z): return f"ZONE::{w}::{z}"
def _shipping_id(w): return f"SHIPPING::{w}"


def _distance(a, b):
    return round(
        abs(float(a.get("x", 0)) - float(b.get("x", 0))) +
        abs(float(a.get("y", 0)) - float(b.get("y", 0))) +
        abs(float(a.get("z", 0)) - float(b.get("z", 0))),
        3
    )


def build_warehouse_graph(bins: list[StorageBin], parameters=None):
    p = parameters or GraphBuildParameters()
    parsed = parse_storage_bins(bins, p)
    g = nx.Graph()
    if not parsed:
        return WarehouseGraphResult(g, [], {"bins": 0, "nodes": 0, "edges": 0})

    warehouse = parsed[0].warehouse or "UNKNOWN"
    by_zone_aisle = defaultdict(list)
    by_zone = defaultdict(list)

    for a in parsed:
        by_zone_aisle[(a.zone, a.aisle)].append(a)
        by_zone[a.zone].append(a)

    for zone, addresses in by_zone.items():
        zid = _zone_id(warehouse, zone)
        g.add_node(
            zid,
            node_type="ZONE",
            warehouse=warehouse,
            zone=zone,
            x=min(a.x for a in addresses) - p.zone_entry_offset_ft,
            y=0.0,
            z=0.0,
            walkable=True,
        )

    for (zone, aisle), addresses in by_zone_aisle.items():
        aid = _aisle_id(warehouse, zone, aisle)
        g.add_node(
            aid,
            node_type="AISLE",
            warehouse=warehouse,
            zone=zone,
            aisle=aisle,
            x=min(a.x for a in addresses),
            y=0.0,
            z=0.0,
            walkable=True,
        )
        zid = _zone_id(warehouse, zone)
        g.add_edge(
            zid,
            aid,
            edge_type="ZONE_TO_AISLE",
            distance_ft=max(_distance(g.nodes[zid], g.nodes[aid]), 0.1),
            walkable=True,
        )

    if p.connect_adjacent_aisles:
        for zone in by_zone:
            ids = sorted(
                [_aisle_id(warehouse, z, a) for (z, a) in by_zone_aisle if z == zone],
                key=lambda n: g.nodes[n]["aisle"],
            )
            for left, right in zip(ids, ids[1:]):
                g.add_edge(
                    left,
                    right,
                    edge_type="CROSS_AISLE",
                    distance_ft=max(_distance(g.nodes[left], g.nodes[right]), 0.1),
                    walkable=True,
                )

    for a in parsed:
        bid = _bin_id(a)
        aid = _aisle_id(warehouse, a.zone, a.aisle)
        g.add_node(
            bid,
            node_type="BIN",
            warehouse=a.warehouse,
            storage_type=a.storage_type,
            storage_bin=a.storage_bin,
            storage_section=a.storage_section,
            picking_area=a.picking_area,
            zone=a.zone,
            aisle=a.aisle,
            bay=a.bay,
            level=a.level,
            x=a.x,
            y=a.y,
            z=a.z,
            coordinate_source=a.coordinate_source,
            is_blocked=a.is_blocked,
            walkable=False,
        )
        access = max(a.bay - 1, 0) * p.bay_spacing_ft + max(a.level - 1, 0) * p.level_spacing_ft
        g.add_edge(
            aid,
            bid,
            edge_type="AISLE_TO_BIN",
            distance_ft=max(access, 0.1),
            walkable=not (p.exclude_blocked_bins_from_routing and a.is_blocked),
        )

    sid = _shipping_id(warehouse)
    g.add_node(
        sid,
        node_type="SHIPPING",
        warehouse=warehouse,
        storage_type="916",
        storage_bin="SHIPPING",
        zone="SHIPPING",
        x=0.0,
        y=0.0,
        z=0.0,
        walkable=True,
    )

    applied = {}
    for zone in sorted(by_zone):
        zid = _zone_id(warehouse, zone)
        d = float(p.zone_distance_ft.get(zone, p.default_zone_distance_ft))
        applied[zone] = d
        g.add_edge(
            sid,
            zid,
            edge_type="SHIPPING_TO_ZONE",
            distance_ft=max(d, 0.1),
            distance_source=(
                "CONFIGURED_ZONE_DISTANCE"
                if zone in p.zone_distance_ft
                else "DEFAULT_ZONE_DISTANCE"
            ),
            walkable=True,
        )

    summary = {
        "warehouse": warehouse,
        "bins": len(parsed),
        "zones": len(by_zone),
        "aisles": len(by_zone_aisle),
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "node_types": dict(Counter(d.get("node_type", "UNKNOWN") for _, d in g.nodes(data=True))),
        "edge_types": dict(Counter(d.get("edge_type", "UNKNOWN") for *_, d in g.edges(data=True))),
        "coordinate_sources": dict(Counter(a.coordinate_source for a in parsed)),
        "storage_types": dict(Counter(a.storage_type for a in parsed)),
        "zones_by_bin_count": dict(Counter(a.zone for a in parsed)),
        "zone_to_shipping_distance_ft": applied,
        "blocked_bins": sum(a.is_blocked for a in parsed),
        "assumption_status": {
            "bin_name_parsing_validated": False,
            "physical_coordinates_validated": False,
            "shipping_anchor_validated": False,
            "zone_shipping_distances_configured": bool(p.zone_distance_ft),
            "walkable_edges_validated": False,
        },
    }
    return WarehouseGraphResult(g, parsed, summary)


def _routing_graph(graph):
    return nx.subgraph_view(
        graph,
        filter_edge=lambda s, t: bool(graph.edges[s, t].get("walkable", True)),
    )


def shortest_path_to_shipping(graph, warehouse, storage_type, storage_bin):
    source = f"BIN::{warehouse}::{storage_type}::{storage_bin}"
    target = _shipping_id(warehouse)
    routable = _routing_graph(graph)
    path = nx.shortest_path(routable, source, target, weight="distance_ft")
    distance = nx.shortest_path_length(routable, source, target, weight="distance_ft")
    breakdown = []
    for left, right in zip(path, path[1:]):
        e = graph.edges[left, right]
        breakdown.append({
            "from": left,
            "to": right,
            "edge_type": e.get("edge_type", ""),
            "distance_ft": float(e.get("distance_ft", 0)),
            "distance_source": e.get("distance_source", ""),
        })
    return {
        "source": source,
        "target": target,
        "distance_ft": round(float(distance), 3),
        "path": path,
        "path_node_count": len(path),
        "edge_breakdown": breakdown,
    }


def export_warehouse_graph(result, output_dir):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    graphml = output / "warehouse_graph.graphml"
    nodes = output / "warehouse_nodes.csv"
    edges = output / "warehouse_edges.csv"
    parsed = output / "parsed_bins.csv"
    summary = output / "warehouse_graph_summary.json"

    nx.write_graphml(result.graph, graphml)
    pd.DataFrame(
        [{"node_id": n, **d} for n, d in result.graph.nodes(data=True)]
    ).to_csv(nodes, index=False)
    pd.DataFrame(
        [{"source": s, "target": t, **d} for s, t, d in result.graph.edges(data=True)]
    ).to_csv(edges, index=False)
    pd.DataFrame([asdict(a) for a in result.parsed_bins]).to_csv(parsed, index=False)

    import json
    summary.write_text(json.dumps(result.summary, indent=2), encoding="utf-8")

    return {
        "graphml": graphml,
        "nodes": nodes,
        "edges": edges,
        "parsed_bins": parsed,
        "summary": summary,
    }
