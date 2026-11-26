from pathlib import Path
import argparse
import json

import networkx as nx
import pandas as pd


def first_col(df, names):
    return next((c for c in names if c in df.columns), None)


def main():
    p = argparse.ArgumentParser(
        description=(
            "Stage 34A: Automatically select high-velocity materials "
            "and better empty target bins for inventory what-if scenarios."
        )
    )
    p.add_argument("--inventory-state", required=True)
    p.add_argument("--ltap", required=True)
    p.add_argument("--lane-graph", required=True)
    p.add_argument("--bin-map", required=True)
    p.add_argument("--output", default="config/scenario_moves.csv")
    p.add_argument("--top-n", type=int, default=5)
    args = p.parse_args()

    inventory = pd.read_csv(
        args.inventory_state,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    ltap = pd.read_csv(
        args.ltap,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    bin_map = pd.read_csv(
        args.bin_map,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    graph = nx.read_graphml(
        args.lane_graph
    )

    # ------------------------------------------------------------
    # Detect relevant fields
    # ------------------------------------------------------------
    material_col = first_col(
        ltap,
        ["MATNR", "material"],
    )

    source_bin_col = first_col(
        ltap,
        ["VLPLA", "source_bin", "storage_bin"],
    )

    source_type_col = first_col(
        ltap,
        ["VLTYP", "source_type", "storage_type"],
    )

    if not material_col or not source_bin_col:
        raise KeyError(
            "LTAP requires MATNR/material and VLPLA/source_bin."
        )

    inventory_bin_col = first_col(
        inventory,
        ["storage_bin", "LGPLA"],
    )

    if not inventory_bin_col:
        raise KeyError(
            "Inventory state requires storage_bin/LGPLA."
        )

    # ------------------------------------------------------------
    # Build historical material/bin activity
    # ------------------------------------------------------------
    activity = ltap.copy()

    activity["material_key"] = (
        activity[material_col]
        .astype(str)
        .str.strip()
    )

    activity["source_bin_key"] = (
        activity[source_bin_col]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    if source_type_col:
        activity["source_type_key"] = (
            activity[source_type_col]
            .astype(str)
            .str.strip()
        )
    else:
        activity["source_type_key"] = ""

    activity = activity[
        (activity["material_key"] != "")
        & (activity["source_bin_key"] != "")
    ].copy()

    stats = (
        activity.groupby(
            [
                "material_key",
                "source_bin_key",
                "source_type_key",
            ],
            as_index=False,
        )
        .size()
        .rename(
            columns={"size": "pick_count"}
        )
    )

    totals = (
        stats.groupby(
            "material_key",
            as_index=False,
        )
        .agg(
            total_picks=("pick_count", "sum")
        )
        .sort_values(
            "total_picks",
            ascending=False,
        )
    )

    # ------------------------------------------------------------
    # Current occupied bins from inventory
    # ------------------------------------------------------------
    occupied_bins = set(
        inventory[inventory_bin_col]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    # ------------------------------------------------------------
    # Normalize lane/bin master
    # ------------------------------------------------------------
    bin_map["storage_bin"] = (
        bin_map["storage_bin"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    bin_map["storage_type"] = (
        bin_map["storage_type"]
        .astype(str)
        .str.strip()
    )

    if "zone" in bin_map.columns:
        bin_map["zone"] = (
            bin_map["zone"]
            .astype(str)
            .str.strip()
        )
    else:
        bin_map["zone"] = ""

    node_by_bin = {
        row.storage_bin: str(row.bin_node)
        for row in bin_map.itertuples()
    }

    # ------------------------------------------------------------
    # Distance-to-pack cache
    # ------------------------------------------------------------
    distance_cache = {}

    def distance_to_pack(storage_bin):
        storage_bin = (
            str(storage_bin)
            .strip()
            .upper()
        )

        if storage_bin in distance_cache:
            return distance_cache[storage_bin]

        node = node_by_bin.get(storage_bin)

        if not node or node not in graph:
            distance_cache[storage_bin] = None
            return None

        try:
            value = float(
                nx.shortest_path_length(
                    graph,
                    node,
                    "PACK::PA2",
                    weight="weight",
                )
            )
        except (
            nx.NetworkXNoPath,
            nx.NodeNotFound,
        ):
            value = None

        distance_cache[storage_bin] = value
        return value

    # ------------------------------------------------------------
    # Select top-N materials and best empty closer bins
    # ------------------------------------------------------------
    used_targets = set()
    selected_rows = []
    diagnostics = []

    for _, material_row in totals.iterrows():

        if len(selected_rows) >= args.top_n:
            break

        material = str(
            material_row["material_key"]
        )

        material_bins = (
            stats[
                stats["material_key"] == material
            ]
            .sort_values(
                "pick_count",
                ascending=False,
            )
        )

        if material_bins.empty:
            continue

        dominant = material_bins.iloc[0]

        source_bin = (
            str(
                dominant["source_bin_key"]
            )
            .strip()
            .upper()
        )

        source_type = str(
            dominant["source_type_key"]
        ).strip()

        source_distance = distance_to_pack(
            source_bin
        )

        if source_distance is None:
            diagnostics.append(
                {
                    "material": material,
                    "source_bin": source_bin,
                    "status": "SOURCE_UNROUTABLE",
                }
            )
            continue

        candidates = bin_map[
            (
                bin_map["storage_bin"]
                != source_bin
            )
            & (
                ~bin_map["storage_bin"]
                .isin(
                    occupied_bins
                    | used_targets
                )
            )
        ].copy()

        if source_type:
            candidates = candidates[
                candidates["storage_type"]
                == source_type
            ]

        best_target = None

        for candidate in candidates.itertuples():

            target_bin = (
                str(candidate.storage_bin)
                .strip()
                .upper()
            )

            target_distance = distance_to_pack(
                target_bin
            )

            if target_distance is None:
                continue

            if target_distance >= source_distance:
                continue

            if (
                best_target is None
                or target_distance
                < best_target["target_distance_ft"]
            ):
                best_target = {
                    "target_bin": target_bin,
                    "target_distance_ft": target_distance,
                    "target_zone": getattr(
                        candidate,
                        "zone",
                        "",
                    ),
                }

        if best_target is None:
            diagnostics.append(
                {
                    "material": material,
                    "source_bin": source_bin,
                    "source_storage_type": source_type,
                    "status": "NO_BETTER_EMPTY_TARGET",
                }
            )
            continue

        source_bin_picks = int(
            dominant["pick_count"]
        )

        savings_per_pick = (
            source_distance
            - best_target[
                "target_distance_ft"
            ]
        )

        selected_rows.append(
            {
                "material": material,
                "source_bin": source_bin,
                "target_bin": best_target[
                    "target_bin"
                ],
                "source_storage_type": source_type,
                "target_zone": best_target[
                    "target_zone"
                ],
                "material_total_picks": int(
                    material_row[
                        "total_picks"
                    ]
                ),
                "source_bin_picks": source_bin_picks,
                "source_distance_ft": round(
                    source_distance,
                    2,
                ),
                "target_distance_ft": round(
                    best_target[
                        "target_distance_ft"
                    ],
                    2,
                ),
                "expected_savings_per_pick_ft": round(
                    savings_per_pick,
                    2,
                ),
                "expected_source_bin_savings_ft": round(
                    savings_per_pick
                    * source_bin_picks,
                    2,
                ),
            }
        )

        used_targets.add(
            best_target["target_bin"]
        )

    if not selected_rows:
        raise ValueError(
            "No valid better empty target bins were found "
            "for the highest-velocity materials."
        )

    selected = pd.DataFrame(
        selected_rows
    )

    output = Path(
        args.output
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Stage 34 input
    selected[
        [
            "material",
            "source_bin",
            "target_bin",
        ]
    ].to_csv(
        output,
        index=False,
    )

    # Diagnostic detail
    detail_path = (
        output.parent
        / (
            output.stem
            + "_selection_detail.csv"
        )
    )

    selected.to_csv(
        detail_path,
        index=False,
    )

    diagnostics_path = (
        output.parent
        / (
            output.stem
            + "_diagnostics.csv"
        )
    )

    pd.DataFrame(
        diagnostics
    ).to_csv(
        diagnostics_path,
        index=False,
    )

    summary = {
        "generated_moves": len(
            selected
        ),
        "historical_picks_covered": int(
            selected[
                "source_bin_picks"
            ].sum()
        ),
        "estimated_travel_savings_ft": round(
            float(
                selected[
                    "expected_source_bin_savings_ft"
                ].sum()
            ),
            2,
        ),
        "moves": selected.to_dict(
            "records"
        ),
        "outputs": {
            "scenario_moves": str(
                output
            ),
            "selection_detail": str(
                detail_path
            ),
            "diagnostics": str(
                diagnostics_path
            ),
        },
        "caveat": (
            "V1 checks empty target + same storage type + shorter lane distance. "
            "It does not yet validate bin capacity, SKU dimensions, weight, "
            "replenishment requirements, or material compatibility."
        ),
    }

    summary_path = (
        output.parent
        / (
            output.stem
            + "_selection_summary.json"
        )
    )

    summary_path.write_text(
        json.dumps(
            summary,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            summary,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
