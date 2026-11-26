from pathlib import Path
import math
import networkx as nx
import pandas as pd


def first_col(df, names):
    return next((c for c in names if c in df.columns), None)


def load_moves(path):
    """
    Load scenario moves robustly.

    Supported examples:

    material,source_bin,target_bin
    12345678,W114909,W020312

    or:

    Material;Source Bin;Target Bin
    12345678;W114909;W020312
    """

    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Scenario moves file not found: {path}")

    # sep=None allows pandas/python engine to detect comma/semicolon/tab.
    moves = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        comment="#",
        sep=None,
        engine="python",
        encoding="utf-8-sig",
    )

    # Normalize column names.
    normalized = {}
    for column in moves.columns:
        key = (
            str(column)
            .strip()
            .lower()
            .replace("-", "_")
            .replace(" ", "_")
        )
        normalized[column] = key

    moves = moves.rename(columns=normalized)

    # Allow a few friendly aliases.
    aliases = {
        "matnr": "material",
        "material_number": "material",
        "sku": "material",
        "from_bin": "source_bin",
        "current_bin": "source_bin",
        "source_storage_bin": "source_bin",
        "to_bin": "target_bin",
        "new_bin": "target_bin",
        "target_storage_bin": "target_bin",
    }

    moves = moves.rename(
        columns={
            column: aliases.get(column, column)
            for column in moves.columns
        }
    )

    if "source_bin" not in moves.columns:
        moves["source_bin"] = ""

    required = {"material", "target_bin"}
    missing = required - set(moves.columns)

    if missing:
        raise KeyError(
            "Scenario moves CSV could not be interpreted.\n"
            f"Required columns: material, target_bin "
            f"(source_bin optional)\n"
            f"Detected columns: {list(moves.columns)}\n"
            f"Missing columns: {sorted(missing)}\n\n"
            "Expected format:\n"
            "material,source_bin,target_bin\n"
            "12345678,W114909,W020312"
        )

    # Clean values.
    for column in ["material", "source_bin", "target_bin"]:
        moves[column] = (
            moves[column]
            .astype(str)
            .str.strip()
        )

    moves["source_bin"] = moves["source_bin"].str.upper()
    moves["target_bin"] = moves["target_bin"].str.upper()

    # Remove accidental blank lines.
    moves = moves[
        (moves["material"] != "")
        & (moves["target_bin"] != "")
    ].copy()

    if moves.empty:
        raise ValueError(
            "scenario_moves.csv has the correct structure, "
            "but contains no scenario moves.\n\n"
            "Add at least one row, for example:\n"
            "material,source_bin,target_bin\n"
            "12345678,W114909,W020312"
        )

    return moves


def evaluate_scenario(
    ltap_path,
    graph_path,
    bin_map_path,
    moves_path,
):
    events = pd.read_csv(
        ltap_path,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    graph = nx.read_graphml(graph_path)

    bin_map = pd.read_csv(
        bin_map_path,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    moves = load_moves(moves_path)

    material_col = first_col(
        events,
        ["MATNR", "material"],
    )

    source_col = first_col(
        events,
        ["VLPLA", "source_bin", "storage_bin"],
    )

    if not material_col or not source_col:
        raise KeyError(
            "LTAP requires MATNR/material and VLPLA/source_bin."
        )

    nodes = {
        str(row.storage_bin).strip().upper(): str(row.bin_node)
        for row in bin_map.itertuples()
    }

    exact_moves = {}
    material_moves = {}

    for row in moves.itertuples():
        if row.source_bin:
            exact_moves[
                (row.material, row.source_bin)
            ] = row.target_bin
        else:
            material_moves[
                row.material
            ] = row.target_bin

    cache = {}

    def distance(storage_bin):
        storage_bin = (
            str(storage_bin)
            .strip()
            .upper()
        )

        if storage_bin in cache:
            return cache[storage_bin]

        node = nodes.get(storage_bin)

        if not node or node not in graph:
            cache[storage_bin] = None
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
            cache[storage_bin] = value
        except (
            nx.NetworkXNoPath,
            nx.NodeNotFound,
        ):
            cache[storage_bin] = None

        return cache[storage_bin]

    rows = []

    baseline_total = 0.0
    scenario_total = 0.0
    affected = 0
    routed = 0
    unrouted = 0

    for index, row in events.iterrows():

        material = (
            str(row[material_col])
            .strip()
        )

        source_bin = (
            str(row[source_col])
            .strip()
            .upper()
        )

        target_bin = exact_moves.get(
            (material, source_bin),
            material_moves.get(
                material,
                source_bin,
            ),
        )

        baseline_distance = distance(
            source_bin
        )

        scenario_distance = distance(
            target_bin
        )

        if (
            baseline_distance is None
            or scenario_distance is None
        ):
            unrouted += 1
            continue

        routed += 1

        changed = (
            target_bin != source_bin
        )

        if changed:
            affected += 1

        baseline_total += baseline_distance
        scenario_total += scenario_distance

        rows.append(
            {
                "event_index": index,
                "material": material,
                "baseline_bin": source_bin,
                "scenario_bin": target_bin,
                "changed": changed,
                "baseline_distance_ft": round(
                    baseline_distance,
                    3,
                ),
                "scenario_distance_ft": round(
                    scenario_distance,
                    3,
                ),
                "distance_saving_ft": round(
                    baseline_distance
                    - scenario_distance,
                    3,
                ),
            }
        )

    detail = pd.DataFrame(rows)

    if len(detail):
        changed_detail = detail[
            detail["changed"] == True
        ].copy()
    else:
        changed_detail = detail

    if len(changed_detail):
        by_material = (
            changed_detail
            .groupby(
                "material",
                as_index=False,
            )
            .agg(
                affected_picks=(
                    "event_index",
                    "count",
                ),
                baseline_distance_ft=(
                    "baseline_distance_ft",
                    "sum",
                ),
                scenario_distance_ft=(
                    "scenario_distance_ft",
                    "sum",
                ),
                distance_saving_ft=(
                    "distance_saving_ft",
                    "sum",
                ),
            )
        )

        by_material["improvement_pct"] = (
            by_material[
                "distance_saving_ft"
            ]
            / by_material[
                "baseline_distance_ft"
            ].replace(0, math.nan)
            * 100
        ).fillna(0)
    else:
        by_material = pd.DataFrame()

    summary = {
        "scenario_moves": len(moves),
        "events": len(events),
        "routed_events": routed,
        "unrouted_events": unrouted,
        "affected_events": affected,
        "baseline_distance_ft": round(
            baseline_total,
            2,
        ),
        "scenario_distance_ft": round(
            scenario_total,
            2,
        ),
        "distance_saving_ft": round(
            baseline_total
            - scenario_total,
            2,
        ),
        "travel_improvement_pct": round(
            (
                (
                    baseline_total
                    - scenario_total
                )
                / baseline_total
                * 100
            )
            if baseline_total
            else 0,
            2,
        ),
        "scenario_definition": moves[
            [
                "material",
                "source_bin",
                "target_bin",
            ]
        ].to_dict("records"),
    }

    return (
        summary,
        detail,
        by_material,
    )
