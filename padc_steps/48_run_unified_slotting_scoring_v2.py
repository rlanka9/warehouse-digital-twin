from __future__ import annotations

from pathlib import Path
import argparse
import json
import math
import re

import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()


def n(s):
    return pd.to_numeric(s, errors="coerce")


def minmax_score(series, higher_is_better=True):
    x = pd.to_numeric(series, errors="coerce")
    valid = x.notna()
    out = pd.Series(0.0, index=x.index)
    if not valid.any():
        return out
    lo, hi = x[valid].min(), x[valid].max()
    if hi == lo:
        out.loc[valid] = 1.0
    else:
        out.loc[valid] = (x.loc[valid] - lo) / (hi - lo)
    if not higher_is_better:
        out.loc[valid] = 1.0 - out.loc[valid]
    return out


def infer_storage_type_from_bin(bin_id: str) -> str:
    """
    PA2 bin naming does not directly encode SAP storage type reliably.
    This fallback intentionally returns blank; real inference comes from
    current inventory/bin observations or the validated bin map if it carries type.
    """
    return ""


def load_optional(path):
    if not path:
        return pd.DataFrame()
    p = Path(path)
    if not p.exists():
        print(f"WARNING optional input not found: {p}", flush=True)
        return pd.DataFrame()
    if p.suffix.lower() == ".parquet":
        return pd.read_parquet(p)
    return pd.read_csv(p, dtype=str, low_memory=False)


def main():
    ap = argparse.ArgumentParser(
        description="Step 48 v2: strategic slotting ranking separated from current-inventory execution readiness."
    )
    ap.add_argument(
        "--ranking",
        default=r"work\PA2\20260101_20260801\results\slotting_optimizer\slotting_opportunity_ranking.csv",
    )
    ap.add_argument(
        "--inventory-dir",
        default=r"work\PA2\production\canonical\inventory",
    )
    ap.add_argument(
        "--constraint-dir",
        default=r"work\PA2\production\results\constraint_slotting",
    )
    ap.add_argument(
        "--bin-map",
        default=r"work\PA2\20260101_20260801\lanes\lane_bin_map.csv",
    )
    ap.add_argument(
        "--replenishment",
        default="",
        help="Optional CSV/Parquet with per-material or per-move replenishment cost fields.",
    )
    ap.add_argument(
        "--congestion",
        default="",
        help="Optional CSV/Parquet with per-target-bin/zone congestion penalty fields.",
    )
    ap.add_argument(
        "--output-dir",
        default=r"work\PA2\production\results\unified_slotting",
    )
    ap.add_argument("--travel-weight", type=float, default=0.60)
    ap.add_argument("--replenishment-weight", type=float, default=0.25)
    ap.add_argument("--congestion-weight", type=float, default=0.15)
    ap.add_argument("--top-n", type=int, action="append", default=[10,25,50])
    args = ap.parse_args()

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    ranking = pd.read_csv(args.ranking, dtype=str, low_memory=False)
    ranking = ranking.rename(columns={"material":"material_id"})

    required = [
        "material_id","source_bin","target_bin",
        "source_storage_type","potential_distance_saving_ft"
    ]
    missing = [c for c in required if c not in ranking.columns]
    if missing:
        raise KeyError("Ranking missing required columns: " + ", ".join(missing))

    for c in [
        "rank","source_bin_picks","material_total_picks","concentration",
        "source_distance_ft","target_distance_ft","savings_per_pick_ft",
        "potential_distance_saving_ft","opportunity_score"
    ]:
        if c in ranking:
            ranking[c] = pd.to_numeric(ranking[c], errors="coerce")

    ranking["material_id"] = clean(ranking["material_id"])
    ranking["source_bin"] = clean(ranking["source_bin"])
    ranking["target_bin"] = clean(ranking["target_bin"])
    ranking["source_storage_type"] = clean(ranking["source_storage_type"])

    # ------------------------------------------------------------------
    # Canonical inputs
    # ------------------------------------------------------------------
    inv_path = Path(args.inventory_dir) / "inventory_segment.parquet"
    mst_path = Path(args.inventory_dir) / "material_storage_constraints.parquet"
    mat_path = Path(args.inventory_dir) / "material_profile.parquet"

    inv = pd.read_parquet(inv_path)
    mst = pd.read_parquet(mst_path)
    mat = pd.read_parquet(mat_path)

    for c in ["material_id","storage_bin","storage_type","batch_id"]:
        if c in inv: inv[c] = clean(inv[c])
    for c in ["material_id","storage_type"]:
        if c in mst: mst[c] = clean(mst[c])
    if "material_id" in mat: mat["material_id"] = clean(mat["material_id"])

    # ------------------------------------------------------------------
    # Target storage-type derivation.
    # 1) current inventory observed at target bin
    # 2) existing bin map if it contains storage type
    # ------------------------------------------------------------------
    observed_bin_type = {}
    if {"storage_bin","storage_type"}.issubset(inv.columns):
        tmp = (
            inv.loc[(inv["storage_bin"]!="") & (inv["storage_type"]!=""),
                    ["storage_bin","storage_type"]]
            .drop_duplicates()
        )
        grouped = tmp.groupby("storage_bin")["storage_type"].agg(
            lambda s: "|".join(sorted(set(s)))
        )
        observed_bin_type = grouped.to_dict()

    binmap_type = {}
    bmp = Path(args.bin_map)
    if bmp.exists():
        bm = pd.read_csv(bmp, dtype=str, low_memory=False)
        bin_col = next((c for c in ["bin","storage_bin","LGPLA","bin_id"] if c in bm.columns), None)
        type_col = next((c for c in ["storage_type","LGTYP","storage_type_id"] if c in bm.columns), None)
        if bin_col and type_col:
            bm[bin_col], bm[type_col] = clean(bm[bin_col]), clean(bm[type_col])
            bx = bm[(bm[bin_col]!="") & (bm[type_col]!="")][[bin_col,type_col]].drop_duplicates()
            binmap_type = (
                bx.groupby(bin_col)[type_col]
                .agg(lambda s: "|".join(sorted(set(s))))
                .to_dict()
            )

    def target_type(bin_id):
        x = observed_bin_type.get(bin_id, "")
        if x and "|" not in x:
            return x, "CURRENT_INVENTORY_OBSERVED"
        y = binmap_type.get(bin_id, "")
        if y and "|" not in y:
            return y, "EXISTING_BIN_MODEL"
        if x:
            return x, "AMBIGUOUS_CURRENT_BIN_TYPE"
        if y:
            return y, "AMBIGUOUS_BIN_MODEL_TYPE"
        return "", "UNKNOWN"

    derived = ranking["target_bin"].apply(target_type)
    ranking["target_storage_type"] = derived.apply(lambda x: x[0])
    ranking["target_storage_type_source"] = derived.apply(lambda x: x[1])

    # ------------------------------------------------------------------
    # Hard constraints
    # ------------------------------------------------------------------
    mst_keys = set()
    if {"material_id","storage_type"}.issubset(mst.columns):
        mst_keys = set(mst["material_id"] + "|" + mst["storage_type"])

    ranking["target_has_explicit_mlgt"] = (
        ranking["material_id"] + "|" + ranking["target_storage_type"]
    ).isin(mst_keys)

    # Current observed material/storage type evidence.
    observed_material_type = set()
    if {"material_id","storage_type"}.issubset(inv.columns):
        observed_material_type = set(
            inv.loc[(inv["material_id"]!="") & (inv["storage_type"]!=""),
                    "material_id"]
            + "|"
            + inv.loc[(inv["material_id"]!="") & (inv["storage_type"]!=""),
                      "storage_type"]
        )

    ranking["target_material_type_observed"] = (
        ranking["material_id"] + "|" + ranking["target_storage_type"]
    ).isin(observed_material_type)

    # Material currently in source bin?
    current_keys = set()
    if {"material_id","storage_bin"}.issubset(inv.columns):
        current_keys = set(inv["material_id"] + "|" + inv["storage_bin"])
    ranking["source_inventory_exists"] = (
        ranking["material_id"] + "|" + ranking["source_bin"]
    ).isin(current_keys)

    # Bin known if target type can be resolved.
    ranking["target_bin_known"] = ranking["target_storage_type"] != ""

    ranking["legal_move"] = True
    ranking["rejection_reason"] = ""

    bad = ~ranking["target_bin_known"]
    ranking.loc[bad, "legal_move"] = False
    ranking.loc[bad, "rejection_reason"] = "UNKNOWN_TARGET_BIN_OR_STORAGE_TYPE"

    bad2 = ~ranking["source_inventory_exists"]
    ranking.loc[bad2 & ranking["legal_move"], "rejection_reason"] = "SOURCE_INVENTORY_NOT_IN_CURRENT_SNAPSHOT"
    # Historical ranking can be older than current snapshot, so do not hard-reject bad2.

    ranking["constraint_confidence"] = "INFERRED"
    ranking.loc[ranking["target_material_type_observed"], "constraint_confidence"] = "CURRENTLY_OBSERVED"
    ranking.loc[ranking["target_has_explicit_mlgt"], "constraint_confidence"] = "MASTER_CONFIRMED"
    ranking.loc[~ranking["legal_move"], "constraint_confidence"] = "REJECTED"

    # ------------------------------------------------------------------
    # Rotation assessment for current source-bin inventory
    # ------------------------------------------------------------------
    source_inv = inv.copy()
    if "rotation_policy" not in source_inv.columns:
        source_inv["rotation_policy"] = "FIFO"

    if "fefo_expiration_date" in source_inv.columns:
        source_inv["_expiry_ok"] = pd.to_datetime(
            source_inv["fefo_expiration_date"], errors="coerce"
        ).notna()
    else:
        source_inv["_expiry_ok"] = False

    if "is_shelf_life_relevant" not in source_inv.columns:
        source_inv["is_shelf_life_relevant"] = False

    source_inv["_rotation_class"] = "FIFO_REQUIRED"
    source_inv.loc[
        source_inv["_expiry_ok"] & source_inv["is_shelf_life_relevant"].fillna(False).astype(bool),
        "_rotation_class"
    ] = "FEFO_REQUIRED"
    source_inv.loc[
        source_inv["_expiry_ok"] & ~source_inv["is_shelf_life_relevant"].fillna(False).astype(bool),
        "_rotation_class"
    ] = "FEFO_AVAILABLE"

    rot = (
        source_inv.groupby(["material_id","storage_bin"])["_rotation_class"]
        .agg(lambda s: "|".join(sorted(set(s))))
        .reset_index()
        .rename(columns={
            "storage_bin":"source_bin",
            "_rotation_class":"rotation_class"
        })
    )
    ranking = ranking.merge(rot, on=["material_id","source_bin"], how="left")
    ranking["rotation_class"] = ranking["rotation_class"].fillna("UNKNOWN_CURRENT_SOURCE")

    # Shelf-life relevant inventory without expiry should go to manual review.
    shelf_ex = set()
    if {"material_id","storage_bin","is_shelf_life_relevant"}.issubset(source_inv.columns):
        x = source_inv[
            source_inv["is_shelf_life_relevant"].fillna(False).astype(bool)
            & ~source_inv["_expiry_ok"]
        ]
        shelf_ex = set(x["material_id"] + "|" + x["storage_bin"])
    ranking["rotation_exception"] = (
        ranking["material_id"] + "|" + ranking["source_bin"]
    ).isin(shelf_ex)
    ranking["rotation_status"] = "PASS"
    ranking.loc[ranking["rotation_exception"], "rotation_status"] = "MANUAL_REVIEW_MISSING_EXPIRY"

    # ------------------------------------------------------------------
    # Optional replenishment cost integration
    # ------------------------------------------------------------------
    replen = load_optional(args.replenishment)
    ranking["replenishment_penalty_raw"] = 0.0
    ranking["replenishment_data_available"] = False

    if not replen.empty:
        replen = replen.rename(columns={"material":"material_id","MATNR":"material_id"})
        if "material_id" in replen:
            replen["material_id"] = clean(replen["material_id"])

            # Find a useful penalty column.
            penalty_col = next(
                (c for c in [
                    "estimated_replenishment_travel_ft",
                    "replenishment_travel_ft",
                    "replenishment_cost",
                    "estimated_replenishments"
                ] if c in replen.columns),
                None
            )
            if penalty_col:
                replen[penalty_col] = pd.to_numeric(replen[penalty_col], errors="coerce")
                rx = replen.groupby("material_id", as_index=False)[penalty_col].sum()
                rx = rx.rename(columns={penalty_col:"_replen_penalty"})
                ranking = ranking.merge(rx, on="material_id", how="left")
                ranking["replenishment_penalty_raw"] = ranking["_replen_penalty"].fillna(0)
                ranking["replenishment_data_available"] = ranking["_replen_penalty"].notna()
                ranking = ranking.drop(columns=["_replen_penalty"])

    # ------------------------------------------------------------------
    # Optional congestion penalty integration
    # ------------------------------------------------------------------
    congestion = load_optional(args.congestion)
    ranking["congestion_penalty_raw"] = 0.0
    ranking["congestion_data_available"] = False

    if not congestion.empty:
        target_key = None
        for c in ["target_bin","storage_bin","bin","LGPLA"]:
            if c in congestion.columns:
                target_key = c
                break
        penalty_col = next(
            (c for c in [
                "congestion_penalty","congestion_score","utilization",
                "queue_seconds","delay_seconds"
            ] if c in congestion.columns),
            None
        )
        if target_key and penalty_col:
            congestion[target_key] = clean(congestion[target_key])
            congestion[penalty_col] = pd.to_numeric(congestion[penalty_col], errors="coerce")
            cx = congestion.groupby(target_key, as_index=False)[penalty_col].mean()
            cx = cx.rename(columns={target_key:"target_bin", penalty_col:"_congestion_penalty"})
            ranking = ranking.merge(cx, on="target_bin", how="left")
            ranking["congestion_penalty_raw"] = ranking["_congestion_penalty"].fillna(0)
            ranking["congestion_data_available"] = ranking["_congestion_penalty"].notna()
            ranking = ranking.drop(columns=["_congestion_penalty"])

    # ------------------------------------------------------------------
    # Unified scoring
    # ------------------------------------------------------------------
    ranking["travel_score"] = minmax_score(
        ranking["potential_distance_saving_ft"], higher_is_better=True
    )
    ranking["replenishment_score"] = minmax_score(
        ranking["replenishment_penalty_raw"], higher_is_better=False
    )
    ranking["congestion_score"] = minmax_score(
        ranking["congestion_penalty_raw"], higher_is_better=False
    )

    # Re-normalize weights according to which optional data sets actually exist.
    active = {"travel": args.travel_weight}
    if ranking["replenishment_data_available"].any():
        active["replenishment"] = args.replenishment_weight
    if ranking["congestion_data_available"].any():
        active["congestion"] = args.congestion_weight

    total_w = sum(active.values())
    weights = {k:v/total_w for k,v in active.items()}

    ranking["unified_score"] = weights["travel"] * ranking["travel_score"]
    if "replenishment" in weights:
        ranking["unified_score"] += weights["replenishment"] * ranking["replenishment_score"]
    if "congestion" in weights:
        ranking["unified_score"] += weights["congestion"] * ranking["congestion_score"]

    # Confidence modifier: do not reject inferred moves, but rank stronger evidence higher.
    confidence_factor = {
        "MASTER_CONFIRMED": 1.00,
        "CURRENTLY_OBSERVED": 0.95,
        "INFERRED": 0.85,
        "REJECTED": 0.00,
    }
    ranking["constraint_confidence_factor"] = (
        ranking["constraint_confidence"].map(confidence_factor).fillna(0.80)
    )

    ranking["final_score"] = (
        ranking["unified_score"] * ranking["constraint_confidence_factor"]
    )

    # Separate strategic opportunity from current execution readiness.
    ranking["recommendation_status"] = "STRATEGIC_RECOMMENDATION"
    ranking.loc[~ranking["legal_move"], "recommendation_status"] = "REJECT"
    ranking.loc[
        ranking["legal_move"] & ranking["rotation_exception"],
        "recommendation_status"
    ] = "MANUAL_REVIEW"

    ranking["execution_status"] = "EXECUTION_REQUIRES_SOURCE_LOOKUP"
    ranking.loc[ranking["source_inventory_exists"], "execution_status"] = "EXECUTION_READY"
    ranking.loc[~ranking["legal_move"], "execution_status"] = "NOT_EXECUTABLE_REJECTED"
    ranking.loc[
        ranking["legal_move"] & ranking["rotation_exception"],
        "execution_status"
    ] = "EXECUTION_REQUIRES_MANUAL_REVIEW"

    # Strategic ranking does not require stock to remain in the historical source bin.
    eligible = ranking[
        ranking["recommendation_status"] == "STRATEGIC_RECOMMENDATION"
    ].copy()
    eligible = eligible.sort_values(
        ["final_score","potential_distance_saving_ft"],
        ascending=[False,False]
    )
    eligible["final_rank"] = range(1, len(eligible)+1)

    ranking = ranking.merge(
        eligible[["material_id","source_bin","target_bin","final_rank"]],
        on=["material_id","source_bin","target_bin"],
        how="left"
    )

    ranking = ranking.sort_values(
        ["final_rank","rank"],
        na_position="last"
    )

    ranking.to_parquet(out/"unified_slotting_ranking.parquet", index=False)
    ranking.to_csv(out/"unified_slotting_ranking.csv", index=False)

    # New constrained Top-N scenarios.
    scenario_counts = {}
    for top_n in sorted(set(args.top_n)):
        sx = eligible.head(top_n)[["material_id","source_bin","target_bin"]].copy()
        sx = sx.rename(columns={"material_id":"material"})
        sx.to_csv(out/f"scenario_constrained_top_{top_n}.csv", index=False)
        scenario_counts[str(top_n)] = len(sx)

    exceptions = ranking[
        (ranking["recommendation_status"] != "STRATEGIC_RECOMMENDATION")
        | (ranking["execution_status"] != "EXECUTION_READY")
    ].copy()
    exceptions.to_csv(out/"unified_slotting_exceptions.csv", index=False)

    summary = {
        "input_ranking_rows": len(ranking),
        "strategic_recommendation_rows": int((ranking["recommendation_status"]=="STRATEGIC_RECOMMENDATION").sum()),
        "manual_review_rows": int((ranking["recommendation_status"]=="MANUAL_REVIEW").sum()),
        "rejected_rows": int((ranking["recommendation_status"]=="REJECT").sum()),
        "execution_ready_rows": int((ranking["execution_status"]=="EXECUTION_READY").sum()),
        "execution_requires_source_lookup_rows": int((ranking["execution_status"]=="EXECUTION_REQUIRES_SOURCE_LOOKUP").sum()),
        "constraint_confidence_counts": ranking["constraint_confidence"].value_counts().to_dict(),
        "rotation_counts": ranking["rotation_class"].value_counts().to_dict(),
        "target_storage_type_source_counts": ranking["target_storage_type_source"].value_counts().to_dict(),
        "score_weights_used": weights,
        "optional_inputs": {
            "replenishment_used": bool(ranking["replenishment_data_available"].any()),
            "congestion_used": bool(ranking["congestion_data_available"].any()),
        },
        "scenario_rows": scenario_counts,
        "scoring_order": [
            "hard_constraint_gate",
            "rotation_validation",
            "travel",
            "replenishment_if_available",
            "congestion_if_available",
            "constraint_confidence_modifier",
        ],
        "outputs": {
            "ranking": str(out/"unified_slotting_ranking.csv"),
            "exceptions": str(out/"unified_slotting_exceptions.csv"),
            "top_scenarios": [
                str(out/f"scenario_constrained_top_{x}.csv")
                for x in sorted(set(args.top_n))
            ],
        },
    }

    (out/"step48_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    print("\nSTEP 48 COMPLETE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
