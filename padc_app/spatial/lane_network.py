from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
import networkx as nx
import pandas as pd
import yaml

from padc_app.spatial.bin_parser_v2 import parse_warehouse_bin

DEFAULT_CONFIG = {
    "warehouse": "PA2",
    "column_spacing_ft": 4.0,
    "aisle_pitch_ft": 12.0,
    "bin_access_ft": 3.0,
    "zone_exit_pair": {"E": None, "W": None, "P": None, "R": None},
    "pack_approach_ft": {"E": 300.0, "W": 160.0, "P": 300.0, "R": 160.0},
    "lane_capacity_per_window": {"AISLE": None, "CROSS_AISLE": None, "ZONE_EXIT": None, "PACK_APPROACH": None},
}

@dataclass
class LaneBuildSummary:
    warehouse: str
    structured_bins: int
    mapped_bins: int
    zones: list[str]
    lane_nodes: int
    lanes: int
    lane_types: dict[str, int]
    assumptions: dict

    def to_dict(self):
        return asdict(self)

def load_lane_config(path=None):
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if not path:
        return cfg
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    for key, value in payload.items():
        if isinstance(value, dict) and isinstance(cfg.get(key), dict):
            cfg[key].update(value)
        else:
            cfg[key] = value
    return cfg

def _bin_col(frame):
    for c in ("storage_bin", "STORAGE_BIN", "LGPLA", "raw_bin"):
        if c in frame.columns:
            return c
    raise KeyError("No storage-bin column found.")

def _type_col(frame):
    for c in ("storage_type", "LGTYP", "Typ"):
        if c in frame.columns:
            return c
    return None

def structure_bins(frame):
    bc = _bin_col(frame)
    tc = _type_col(frame)
    rows = []
    for _, source in frame.iterrows():
        parsed = parse_warehouse_bin(source[bc])
        if not parsed:
            continue
        r = parsed.to_dict()
        r["storage_bin"] = parsed.raw_bin
        r["storage_type"] = str(source[tc]).strip() if tc else ""
        rows.append(r)
    return pd.DataFrame(rows)

def _add_lane(graph, left, right, lane_id, lane_type, zone, length_ft, capacity=None, **attrs):
    graph.add_edge(
        left, right,
        lane_id=lane_id,
        lane_type=lane_type,
        zone=zone,
        length_ft=float(length_ft),
        weight=float(length_ft),
        capacity="" if capacity is None else float(capacity),
        **attrs,
    )

def build_lane_network(bins, config):
    structured = structure_bins(bins)
    if structured.empty:
        raise ValueError("No bins matched the PA2 bin structure.")

    graph = nx.Graph()
    bin_map = []
    zones = sorted(z for z in structured["zone"].astype(str).unique() if z)
    caps = config.get("lane_capacity_per_window", {})
    col_spacing = float(config["column_spacing_ft"])
    aisle_pitch = float(config["aisle_pitch_ft"])
    bin_access = float(config["bin_access_ft"])

    graph.add_node("PACK::PA2", node_type="PACK", zone="PACK")

    for zone in zones:
        zb = structured[structured["zone"] == zone].copy()
        pairs = sorted(zb["aisle_pair"].astype(int).unique())
        front_nodes = {}

        for pair in pairs:
            pb = zb[zb["aisle_pair"].astype(int) == pair]
            cols = sorted(pb["column"].astype(int).unique())
            if not cols:
                continue

            for col in cols:
                node = f"LANE_NODE::{zone}::A{pair:02d}::C{col:02d}"
                graph.add_node(node, node_type="LANE_COLUMN", zone=zone, aisle_pair=pair, column=col)

            for c1, c2 in zip(cols, cols[1:]):
                n1 = f"LANE_NODE::{zone}::A{pair:02d}::C{c1:02d}"
                n2 = f"LANE_NODE::{zone}::A{pair:02d}::C{c2:02d}"
                _add_lane(
                    graph, n1, n2,
                    f"LANE::{zone}::AISLE::{pair:02d}::C{c1:02d}-C{c2:02d}",
                    "AISLE", zone,
                    col_spacing * abs(c2-c1),
                    caps.get("AISLE"),
                    aisle_pair=pair,
                    column_from=c1,
                    column_to=c2,
                )
            front_nodes[pair] = f"LANE_NODE::{zone}::A{pair:02d}::C{min(cols):02d}"

        for p1, p2 in zip(pairs, pairs[1:]):
            if p1 in front_nodes and p2 in front_nodes:
                _add_lane(
                    graph, front_nodes[p1], front_nodes[p2],
                    f"LANE::{zone}::CROSS::A{p1:02d}-A{p2:02d}",
                    "CROSS_AISLE", zone,
                    aisle_pitch * abs(p2-p1),
                    caps.get("CROSS_AISLE"),
                    aisle_pair_from=p1,
                    aisle_pair_to=p2,
                )

        configured_exit = config.get("zone_exit_pair", {}).get(zone)
        if configured_exit is None:
            exit_pair = pairs[len(pairs)//2]
            exit_source = "MEDIAN_PAIR_ASSUMPTION"
        else:
            exit_pair = int(configured_exit)
            exit_source = "CONFIGURED"

        if exit_pair not in front_nodes:
            raise ValueError(f"Zone {zone}: exit pair {exit_pair} not found.")

        exit_node = f"ZONE_EXIT::{zone}"
        graph.add_node(exit_node, node_type="ZONE_EXIT", zone=zone, exit_pair=exit_pair)
        _add_lane(
            graph, front_nodes[exit_pair], exit_node,
            f"LANE::{zone}::ZONE_EXIT", "ZONE_EXIT", zone, 5.0,
            caps.get("ZONE_EXIT"), exit_pair=exit_pair, exit_source=exit_source,
        )
        _add_lane(
            graph, exit_node, "PACK::PA2",
            f"LANE::{zone}::PACK_APPROACH", "PACK_APPROACH", zone,
            float(config.get("pack_approach_ft", {}).get(zone, 200.0)),
            caps.get("PACK_APPROACH"),
            distance_source="CONFIGURED_ZONE_APPROACH",
        )

        for _, row in zb.iterrows():
            pair = int(row["aisle_pair"])
            col = int(row["column"])
            lane_node = f"LANE_NODE::{zone}::A{pair:02d}::C{col:02d}"
            if lane_node not in graph:
                continue
            bin_node = f"BIN::{row['storage_bin']}"
            graph.add_node(
                bin_node, node_type="BIN", zone=zone,
                storage_bin=row["storage_bin"], storage_type=row["storage_type"],
                aisle=int(row["aisle"]), aisle_pair=pair, side=row["side"],
                column=col, row=int(row["row"]),
            )
            _add_lane(
                graph, bin_node, lane_node,
                f"ACCESS::{row['storage_bin']}", "BIN_ACCESS", zone,
                bin_access, None, storage_bin=row["storage_bin"],
            )
            bin_map.append({
                "storage_type": row["storage_type"],
                "storage_bin": row["storage_bin"],
                "zone": zone,
                "aisle": int(row["aisle"]),
                "aisle_pair": pair,
                "side": row["side"],
                "column": col,
                "row": int(row["row"]),
                "bin_node": bin_node,
                "lane_node": lane_node,
            })

    lane_types = {}
    for _, _, attrs in graph.edges(data=True):
        lt = attrs.get("lane_type", "UNKNOWN")
        lane_types[lt] = lane_types.get(lt, 0) + 1

    summary = LaneBuildSummary(
        warehouse=str(config.get("warehouse", "PA2")),
        structured_bins=len(structured),
        mapped_bins=len(bin_map),
        zones=zones,
        lane_nodes=sum(1 for _, a in graph.nodes(data=True) if a.get("node_type") != "BIN"),
        lanes=graph.number_of_edges(),
        lane_types=lane_types,
        assumptions={
            "column_spacing_ft": col_spacing,
            "aisle_pitch_ft": aisle_pitch,
            "bin_access_ft": bin_access,
            "zone_exit_pair": config.get("zone_exit_pair", {}),
            "pack_approach_ft": config.get("pack_approach_ft", {}),
            "note": "Exit corridor and lane capacities remain calibration parameters.",
        },
    )
    return graph, pd.DataFrame(bin_map), summary
