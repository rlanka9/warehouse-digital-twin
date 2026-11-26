from __future__ import annotations

from pathlib import Path
import argparse, json
import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()


def num(s):
    return pd.to_numeric(s, errors="coerce")


def truthy(s):
    return clean(s).str.upper().isin({"X","1","Y","YES","TRUE"})


def main():
    ap = argparse.ArgumentParser(
        description="Step 47 - constraint-aware slotting gate using canonical PA2 inventory."
    )
    ap.add_argument("--inventory-dir", default=r"work\PA2\production\canonical\inventory")
    ap.add_argument("--output-dir", default=r"work\PA2\production\results\constraint_slotting")
    ap.add_argument(
        "--existing-bin-map",
        default=r"work\PA2\20260101_20260801\lanes\lane_bin_map.csv",
        help="Existing validated PA2 bin model; no LAGP rebuild.",
    )
    ap.add_argument(
        "--proposals",
        default="",
        help="Optional CSV/Parquet of candidate moves. Recognized columns include material_id/MATNR, "
             "source_storage_type/source_bin and target_storage_type/target_bin.",
    )
    a = ap.parse_args()

    root, out = Path(a.inventory_dir), Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    def rp(name):
        p = root / name
        if not p.exists():
            raise FileNotFoundError(p)
        return pd.read_parquet(p)

    print("Loading canonical inputs...", flush=True)
    inv = rp("inventory_segment.parquet")
    mat = rp("material_profile.parquet")
    mst = rp("material_storage_constraints.parquet")
    st = rp("storage_type_constraints.parquet")
    slot = rp("slotting_constraint_base.parquet")

    print(f"  Inventory segments : {len(inv):,}")
    print(f"  Materials          : {len(mat):,}")
    print(f"  Material/ST rules  : {len(mst):,}")
    print(f"  Storage types      : {len(st):,}")

    # ------------------------------------------------------------
    # A. Rotation policy: data capability vs business applicability
    # ------------------------------------------------------------
    print("\nBuilding rotation policy...", flush=True)

    r = inv[[c for c in [
        "inventory_segment_id","material_id","batch_id","plant","storage_type","storage_bin",
        "fifo_date","fifo_date_source","fefo_expiration_date","fefo_expiration_source",
        "is_shelf_life_relevant","is_batch_managed"
    ] if c in inv.columns]].copy()

    fifo_ok = pd.to_datetime(r.get("fifo_date"), errors="coerce").notna()
    fefo_ok = pd.to_datetime(r.get("fefo_expiration_date"), errors="coerce").notna()
    shelf = r.get("is_shelf_life_relevant", pd.Series(False, index=r.index)).fillna(False).astype(bool)

    r["fifo_data_available"] = fifo_ok
    r["fefo_data_available"] = fefo_ok

    # Explicit distinction requested:
    # REQUIRED = master says shelf-life relevant and expiry exists.
    # AVAILABLE = expiry exists but master does not prove FEFO requirement.
    # FIFO_REQUIRED = no usable expiry but FIFO date exists.
    # UNKNOWN = insufficient rotation data.
    r["rotation_class"] = "ROTATION_UNKNOWN"
    r.loc[fifo_ok & ~fefo_ok, "rotation_class"] = "FIFO_REQUIRED"
    r.loc[fefo_ok & ~shelf, "rotation_class"] = "FEFO_AVAILABLE"
    r.loc[fefo_ok & shelf, "rotation_class"] = "FEFO_REQUIRED"

    # Shelf-life relevant but missing expiry is an operational exception.
    r["rotation_exception"] = ""
    r.loc[shelf & ~fefo_ok, "rotation_exception"] = "SHELF_LIFE_RELEVANT_WITHOUT_VALID_EXPIRY"

    r.to_parquet(out/"rotation_policy.parquet", index=False)
    r.to_csv(out/"rotation_policy.csv", index=False)

    # ------------------------------------------------------------
    # B. Current-state hard constraint assessment
    # ------------------------------------------------------------
    print("Assessing current inventory constraints...", flush=True)
    c = slot.copy()

    for col in ["putaway_block","stock_removal_block"]:
        if col not in c: c[col] = ""

    c["is_putaway_blocked"] = clean(c["putaway_block"]) != ""
    c["is_removal_blocked"] = clean(c["stock_removal_block"]) != ""

    # MLGT explicit rule coverage. Absence is UNKNOWN/INFERRED, not prohibited.
    if "has_material_storage_type_master" not in c:
        c["has_material_storage_type_master"] = False

    c["master_constraint_class"] = "INFERRED_ALLOWED"
    c.loc[c["has_material_storage_type_master"].fillna(False), "master_constraint_class"] = "EXPLICIT_MASTER_DATA"

    c["current_state_status"] = "ELIGIBLE_FOR_EVALUATION"
    c.loc[c["is_putaway_blocked"] | c["is_removal_blocked"], "current_state_status"] = "BLOCKED"

    c = c.merge(
        r[["inventory_segment_id","rotation_class","rotation_exception"]],
        on="inventory_segment_id", how="left"
    )

    c.to_parquet(out/"current_inventory_constraint_assessment.parquet", index=False)
    c.to_csv(out/"current_inventory_constraint_assessment.csv", index=False)

    # ------------------------------------------------------------
    # C. Candidate move legality gate (if proposals supplied)
    # ------------------------------------------------------------
    proposal_result = pd.DataFrame()
    if a.proposals:
        pp = Path(a.proposals)
        if not pp.exists():
            raise FileNotFoundError(pp)
        p = pd.read_parquet(pp) if pp.suffix.lower() == ".parquet" else pd.read_csv(pp, dtype=str)
        print(f"Evaluating {len(p):,} candidate moves...", flush=True)

        aliases = {
            "MATNR":"material_id",
            "source_bin":"source_bin",
            "old_bin":"source_bin",
            "target_bin":"target_bin",
            "new_bin":"target_bin",
            "source_storage_type":"source_storage_type",
            "old_storage_type":"source_storage_type",
            "target_storage_type":"target_storage_type",
            "new_storage_type":"target_storage_type",
        }
        p = p.rename(columns={k:v for k,v in aliases.items() if k in p.columns})
        if "material_id" not in p:
            raise ValueError("Proposal file must contain material_id or MATNR.")
        p["material_id"] = clean(p["material_id"])

        # Current material facts.
        mf = mat.drop_duplicates("material_id")
        p = p.merge(
            mf[[x for x in [
                "material_id","material_type","is_batch_managed","is_shelf_life_relevant",
                "stock_placement_indicator","stock_removal_indicator"
            ] if x in mf.columns]],
            on="material_id", how="left"
        )

        # Explicit target MLGT existence.
        if "target_storage_type" in p and not mst.empty:
            mm = mst.copy()
            mm["material_id"] = clean(mm["material_id"])
            mm["storage_type"] = clean(mm["storage_type"])
            explicit = set(mm["material_id"] + "|" + mm["storage_type"])
            p["target_has_explicit_mlgt"] = (
                clean(p["material_id"]) + "|" + clean(p["target_storage_type"])
            ).isin(explicit)
        else:
            p["target_has_explicit_mlgt"] = False

        # Existing bin-map validation. We deliberately reuse it.
        binmap_path = Path(a.existing_bin_map)
        valid_bins = set()
        if binmap_path.exists():
            bm = pd.read_csv(binmap_path, dtype=str)
            # Find likely bin column.
            candidates = [x for x in ["bin","storage_bin","LGPLA","bin_id"] if x in bm.columns]
            if candidates:
                valid_bins = set(clean(bm[candidates[0]])) - {""}

        p["target_bin_known"] = True
        if valid_bins and "target_bin" in p:
            p["target_bin_known"] = clean(p["target_bin"]).isin(valid_bins)

        # Hard gate. No MLGT record alone NEVER rejects.
        p["legal_move"] = True
        p["rejection_reason"] = ""

        bad = ~p["target_bin_known"]
        p.loc[bad, "legal_move"] = False
        p.loc[bad, "rejection_reason"] = "UNKNOWN_TARGET_BIN"

        # If the current inventory for this material is blocked, flag for manual review.
        blocked_materials = set(
            clean(c.loc[c["current_state_status"] == "BLOCKED", "material_id"])
        )
        p["material_has_blocked_inventory"] = clean(p["material_id"]).isin(blocked_materials)

        p["constraint_confidence"] = "INFERRED"
        p.loc[p["target_has_explicit_mlgt"], "constraint_confidence"] = "MASTER_DATA_SUPPORTED"
        p.loc[~p["legal_move"], "constraint_confidence"] = "REJECTED"

        # Optimization eligibility only after hard gate.
        p["optimization_status"] = "READY_FOR_SCORING"
        p.loc[~p["legal_move"], "optimization_status"] = "REJECTED_HARD_CONSTRAINT"
        p.loc[p["legal_move"] & p["material_has_blocked_inventory"],
              "optimization_status"] = "MANUAL_REVIEW_BLOCKED_STOCK"

        proposal_result = p
        p.to_parquet(out/"candidate_move_constraint_results.parquet", index=False)
        p.to_csv(out/"candidate_move_constraint_results.csv", index=False)

    # ------------------------------------------------------------
    # D. Summary
    # ------------------------------------------------------------
    rotation_counts = r["rotation_class"].value_counts().to_dict()
    exception_counts = r.loc[r["rotation_exception"] != "", "rotation_exception"].value_counts().to_dict()

    summary = {
        "inventory_segments": len(inv),
        "materials": int(inv["material_id"].nunique()),
        "architecture": {
            "optimizer_reads_sap_tables_directly": False,
            "canonical_inputs": [
                "inventory_segment",
                "material_profile",
                "material_storage_constraints",
                "storage_type_constraints",
                "slotting_constraint_base"
            ],
            "bin_model_strategy": "REUSE_EXISTING_PA2_BIN_MODEL"
        },
        "rotation": {
            "counts": rotation_counts,
            "exceptions": exception_counts,
            "definition": {
                "FEFO_REQUIRED": "Shelf-life relevant in material master and valid expiry available.",
                "FEFO_AVAILABLE": "Valid expiry exists but material master does not prove FEFO is mandatory.",
                "FIFO_REQUIRED": "No valid expiry; usable FIFO date exists.",
                "ROTATION_UNKNOWN": "Neither usable FIFO nor FEFO date is available."
            }
        },
        "constraints": {
            "explicit_master_segments": int(c["has_material_storage_type_master"].fillna(False).sum()),
            "inferred_segments": int((~c["has_material_storage_type_master"].fillna(False)).sum()),
            "blocked_segments": int((c["current_state_status"] == "BLOCKED").sum()),
            "principle": "Missing MLGT does not mean prohibited; it means constraint confidence is inferred."
        },
        "candidate_moves": {
            "input_rows": len(proposal_result),
            "legal": int(proposal_result["legal_move"].sum()) if len(proposal_result) else 0,
            "rejected": int((~proposal_result["legal_move"]).sum()) if len(proposal_result) else 0,
            "note": "Travel, replenishment and congestion scoring are intentionally downstream of this hard-constraint gate."
        },
        "next_scoring_order": [
            "hard_constraint_gate",
            "rotation_policy",
            "travel",
            "replenishment",
            "congestion"
        ],
        "outputs": {
            "rotation_policy": str(out/"rotation_policy.parquet"),
            "current_inventory_constraint_assessment": str(out/"current_inventory_constraint_assessment.parquet"),
            "candidate_move_constraint_results": str(out/"candidate_move_constraint_results.parquet") if len(proposal_result) else None
        }
    }

    (out/"step47_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nSTEP 47 COMPLETE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
