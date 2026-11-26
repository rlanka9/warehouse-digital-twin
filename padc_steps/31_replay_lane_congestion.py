from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import math

import networkx as nx
import pandas as pd


def first_col(frame, names):
    return next((name for name in names if name in frame.columns), None)


def normalize_time(value):
    text = str(value or "").strip()
    if not text:
        return "00:00:00"
    if ":" in text:
        parts = text.split(":")
        parts = (parts + ["00", "00"])[:3]
        return ":".join(p.zfill(2) for p in parts)
    digits = "".join(ch for ch in text if ch.isdigit()).zfill(6)[-6:]
    return f"{digits[:2]}:{digits[2:4]}:{digits[4:6]}"


def build_timestamp(frame):
    date_col = first_col(
        frame,
        ["BDATU", "QDATU", "CONF_DATE", "CONFDATE", "date", "timestamp"],
    )
    time_col = first_col(
        frame,
        ["BZEIT", "QZEIT", "CONF_TIME", "CONFTIME", "time"],
    )

    if date_col == "timestamp":
        return pd.to_datetime(frame[date_col], errors="coerce")

    if not date_col:
        return pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")

    dates = frame[date_col].astype(str).str.strip()
    parsed = pd.to_datetime(dates, errors="coerce", format="%Y%m%d")
    if parsed.notna().sum() == 0:
        parsed = pd.to_datetime(dates, errors="coerce")

    if time_col:
        combined = (
            parsed.dt.strftime("%Y-%m-%d")
            + " "
            + frame[time_col].map(normalize_time)
        )
        return pd.to_datetime(combined, errors="coerce")

    return parsed


def severity(utilization):
    if utilization >= 1.0:
        return "CRITICAL"
    if utilization >= 0.85:
        return "HIGH"
    if utilization >= 0.65:
        return "MEDIUM"
    return "LOW"


def main():
    p = argparse.ArgumentParser(
        description="Stage 31: Replay outbound picks through PA2 lane network."
    )
    p.add_argument("--ltap", required=True)
    p.add_argument("--lane-graph", required=True)
    p.add_argument("--bin-map", required=True)
    p.add_argument("--window-minutes", type=int, default=15)
    p.add_argument("--output-dir", required=True)
    a = p.parse_args()

    events = pd.read_csv(a.ltap, dtype=str, keep_default_na=False, low_memory=False)
    graph = nx.read_graphml(a.lane_graph)
    bin_map = pd.read_csv(a.bin_map, dtype=str, keep_default_na=False)

    bin_col = first_col(events, ["VLPLA", "source_bin", "storage_bin", "LGPLA"])
    if not bin_col:
        raise KeyError("Could not identify source bin field (VLPLA/source_bin).")

    events["_timestamp"] = build_timestamp(events)

    lookup = {
        str(row["storage_bin"]).strip().upper(): row["bin_node"]
        for _, row in bin_map.iterrows()
    }

    user_col = first_col(events, ["PERNR", "USER", "user", "UNAME", "QNAME"])
    to_col = first_col(events, ["TANUM", "transfer_order"])

    total_lane = Counter()
    window_lane = Counter()
    lane_picker = defaultdict(set)
    lane_to = defaultdict(set)
    unrouted = []
    routed = 0

    for index, row in events.iterrows():
        storage_bin = str(row[bin_col]).strip().upper()
        source = lookup.get(storage_bin)

        if not source or source not in graph:
            unrouted.append({
                "row": int(index),
                "storage_bin": storage_bin,
                "reason": "BIN_NOT_IN_LANE_MAP",
            })
            continue

        try:
            path = nx.shortest_path(
                graph,
                source,
                "PACK::PA2",
                weight="weight",
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            unrouted.append({
                "row": int(index),
                "storage_bin": storage_bin,
                "reason": "NO_LANE_ROUTE",
            })
            continue

        timestamp = row["_timestamp"]
        window = (
            "UNKNOWN"
            if pd.isna(timestamp)
            else timestamp.floor(f"{a.window_minutes}min").isoformat()
        )

        picker = str(row[user_col]).strip() if user_col else "UNKNOWN"
        transfer_order = str(row[to_col]).strip() if to_col else str(index)

        for left, right in zip(path, path[1:]):
            attrs = graph.get_edge_data(left, right) or {}
            if attrs.get("lane_type") == "BIN_ACCESS":
                continue

            lane_id = attrs.get("lane_id", f"{left}->{right}")
            total_lane[lane_id] += 1
            window_lane[(window, lane_id)] += 1
            lane_picker[(window, lane_id)].add(picker)
            lane_to[(window, lane_id)].add(transfer_order)

        routed += 1

    lane_attrs = {}
    for _, _, attrs in graph.edges(data=True):
        lane_id = attrs.get("lane_id")
        if lane_id:
            lane_attrs[lane_id] = attrs

    window_rows = []
    for (window, lane_id), traversals in window_lane.items():
        attrs = lane_attrs.get(lane_id, {})
        cap_raw = attrs.get("capacity", "")
        try:
            capacity = float(cap_raw)
            if math.isnan(capacity):
                capacity = None
        except (TypeError, ValueError):
            capacity = None

        utilization = (
            traversals / capacity
            if capacity is not None and capacity > 0
            else None
        )

        window_rows.append({
            "time_window": window,
            "lane_id": lane_id,
            "lane_type": attrs.get("lane_type", ""),
            "zone": attrs.get("zone", ""),
            "traversals": traversals,
            "unique_pickers": len(lane_picker[(window, lane_id)]),
            "unique_transfer_orders": len(lane_to[(window, lane_id)]),
            "capacity": capacity,
            "utilization": utilization,
            "severity": (
                severity(utilization)
                if utilization is not None
                else "UNCALIBRATED"
            ),
        })

    window_df = pd.DataFrame(window_rows)

    if len(window_df):
        type_p95 = (
            window_df.groupby("lane_type")["traversals"]
            .quantile(0.95)
            .replace(0, 1)
            .to_dict()
        )
        window_df["traffic_intensity"] = window_df.apply(
            lambda r: min(
                float(r["traversals"]) / float(type_p95.get(r["lane_type"], 1)),
                1.5,
            ),
            axis=1,
        )
    else:
        window_df = pd.DataFrame(columns=[
            "time_window", "lane_id", "lane_type", "zone",
            "traversals", "unique_pickers", "unique_transfer_orders",
            "capacity", "utilization", "severity", "traffic_intensity",
        ])

    lane_rows = []
    for lane_id, traversals in total_lane.items():
        attrs = lane_attrs.get(lane_id, {})
        subset = window_df[window_df["lane_id"] == lane_id]
        peak_window = int(subset["traversals"].max()) if len(subset) else 0
        peak_intensity = float(subset["traffic_intensity"].max()) if len(subset) else 0.0

        cap_raw = attrs.get("capacity", "")
        try:
            capacity = float(cap_raw)
            if math.isnan(capacity):
                capacity = None
        except (TypeError, ValueError):
            capacity = None

        utilization = (
            peak_window / capacity
            if capacity is not None and capacity > 0
            else None
        )

        lane_rows.append({
            "lane_id": lane_id,
            "lane_type": attrs.get("lane_type", ""),
            "zone": attrs.get("zone", ""),
            "length_ft": attrs.get("length_ft", ""),
            "traversals": traversals,
            "peak_window_traversals": peak_window,
            "peak_traffic_intensity": round(peak_intensity, 4),
            "capacity": capacity,
            "utilization": utilization,
            "severity": (
                severity(utilization)
                if utilization is not None
                else ("HOTSPOT" if peak_intensity >= 0.85 else "TRAFFIC_ONLY")
            ),
        })

    lane_df = pd.DataFrame(lane_rows)
    if len(lane_df):
        lane_df = lane_df.sort_values(
            ["traversals", "peak_window_traversals"],
            ascending=False,
        )

    known = window_df[window_df["time_window"] != "UNKNOWN"].copy()
    if len(known):
        known["_dt"] = pd.to_datetime(known["time_window"], errors="coerce")
        hourly = (
            known.dropna(subset=["_dt"])
            .assign(hour=lambda x: x["_dt"].dt.hour)
            .groupby("hour", as_index=False)
            .agg(
                pick_events=("traversals", "sum"),
                active_lanes=("lane_id", "nunique"),
                max_lane_traffic=("traversals", "max"),
            )
        )
    else:
        hourly = pd.DataFrame(
            columns=["hour", "pick_events", "active_lanes", "max_lane_traffic"]
        )

    out = Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    lane_df.to_csv(out/"congestion_by_lane.csv", index=False)
    window_df.to_csv(out/"congestion_by_lane_window.csv", index=False)
    hourly.to_csv(out/"congestion_by_hour.csv", index=False)
    pd.DataFrame(unrouted).to_csv(out/"congestion_unrouted.csv", index=False)

    summary = {
        "events": len(events),
        "routed_events": routed,
        "unrouted_events": len(unrouted),
        "window_minutes": a.window_minutes,
        "active_lanes": len(lane_df),
        "total_lane_traversals": int(lane_df["traversals"].sum()) if len(lane_df) else 0,
        "capacity_calibrated_lanes": int(lane_df["capacity"].notna().sum()) if len(lane_df) else 0,
        "top_hotspots": (
            lane_df.head(10)[[
                "lane_id", "lane_type", "zone", "traversals",
                "peak_window_traversals", "peak_traffic_intensity", "severity"
            ]].to_dict("records")
            if len(lane_df) else []
        ),
        "note": (
            "traffic_intensity is a relative 95th-percentile traffic proxy. "
            "True utilization requires calibrated lane capacity."
        ),
    }

    (out/"congestion_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
