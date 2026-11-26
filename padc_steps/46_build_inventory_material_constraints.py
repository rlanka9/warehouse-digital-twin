from __future__ import annotations

from pathlib import Path
import argparse
import json
import math
import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()

def num(s):
    return pd.to_numeric(clean(s).str.replace(",", "", regex=False), errors="coerce")

def load(staging, name):
    p = Path(staging) / f"{name}.parquet"
    if not p.exists():
        print(f"  WARNING: {name} not found: {p}", flush=True)
        return pd.DataFrame()
    d = pd.read_parquet(p)
    print(f"  {name:<8} {len(d):>12,} rows", flush=True)
    return d

def first_col(df, names):
    for c in names:
        if c in df.columns:
            return c
    return None

def norm_ids(df, cols):
    df = df.copy()
    for c in cols:
        if c in df.columns:
            df[c] = clean(df[c])
    return df

def dedupe(df, keys):
    keys = [k for k in keys if k in df.columns]
    return df.drop_duplicates(keys, keep="first") if keys else df

def main():
    ap = argparse.ArgumentParser(
        description="Step 46: Build canonical InventorySegment, MaterialProfile and StorageConstraint for PA2."
    )
    ap.add_argument("--staging-dir", default=r"work\PA2\production\staging")
    ap.add_argument("--lagp-parquet", default=r"work\PA2\20260101_20260801\canonical\LAGP.parquet")
    ap.add_argument("--warehouse", default="PA2")
    ap.add_argument("--output-dir", default=r"work\PA2\production\canonical\inventory")
    a = ap.parse_args()

    out = Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("Loading production sources...", flush=True)
    lqua = norm_ids(load(a.staging_dir, "LQUA"),
                    ["LGNUM","LGTYP","LGPLA","MATNR","CHARG","LQNUM","BESTQ","SOBKZ","SONUM"])
    mara = norm_ids(load(a.staging_dir, "MARA"), ["MATNR","MTART","MEINS","MATKL"])
    marm = norm_ids(load(a.staging_dir, "MARM"), ["MATNR","MEINH"])
    mlgn = norm_ids(load(a.staging_dir, "MLGN"), ["LGNUM","MATNR"])
    mlgt = norm_ids(load(a.staging_dir, "MLGT"), ["LGNUM","LGTYP","MATNR"])
    mch1 = norm_ids(load(a.staging_dir, "MCH1"), ["MATNR","CHARG"])
    mcha = norm_ids(load(a.staging_dir, "MCHA"), ["MATNR","CHARG","WERKS"])
    mchb = norm_ids(load(a.staging_dir, "MCHB"), ["MATNR","CHARG","WERKS","LGORT"])
    t301 = norm_ids(load(a.staging_dir, "T301"), ["LGNUM","LGTYP"])

    lagp_path = Path(a.lagp_parquet)
    if lagp_path.exists():
        lagp = norm_ids(pd.read_parquet(lagp_path), ["LGNUM","LGTYP","LGPLA"])
        print(f"  LAGP     {len(lagp):>12,} rows", flush=True)
    else:
        lagp = pd.DataFrame()
        print(f"  WARNING: LAGP not found at {lagp_path}", flush=True)

    # Scope WM-specific tables to warehouse.
    for name, d in [("LQUA", lqua), ("MLGN", mlgn), ("MLGT", mlgt), ("T301", t301), ("LAGP", lagp)]:
        if not d.empty and "LGNUM" in d.columns:
            scoped = d[d["LGNUM"] == a.warehouse].copy()
            if name == "LQUA": lqua = scoped
            elif name == "MLGN": mlgn = scoped
            elif name == "MLGT": mlgt = scoped
            elif name == "T301": t301 = scoped
            elif name == "LAGP": lagp = scoped

    # ------------------------------------------------------------------
    # Material universe: current PA2 inventory first.
    # ------------------------------------------------------------------
    materials = set(clean(lqua["MATNR"])) - {""} if "MATNR" in lqua.columns else set()
    print(f"PA2 current-inventory material universe: {len(materials):,}", flush=True)

    def scope_material(d):
        if d.empty or "MATNR" not in d.columns:
            return d
        return d[d["MATNR"].isin(materials)].copy()

    mara_s = scope_material(mara)
    marm_s = scope_material(marm)
    mlgn_s = scope_material(mlgn)
    mlgt_s = scope_material(mlgt)
    mch1_s = scope_material(mch1)
    mcha_s = scope_material(mcha)
    mchb_s = scope_material(mchb)

    # ------------------------------------------------------------------
    # MATERIAL PROFILE
    # One row/material; preserve key SAP constraint attributes if present.
    # ------------------------------------------------------------------
    material = pd.DataFrame({"material_id": sorted(materials)})

    if not mara_s.empty:
        keep = ["MATNR"] + [c for c in [
            "MTART","MATKL","MEINS","MSTAE","MSTAV","XCHPF",
            "MHDHB","MHDLP","IPRKZ","TEMPB","RAUBE","TRAGR",
            "BRGEW","NTGEW","GEWEI","VOLUM","VOLEH"
        ] if c in mara_s.columns]
        x = dedupe(mara_s[keep], ["MATNR"]).rename(columns={
            "MATNR":"material_id","MTART":"material_type","MATKL":"material_group",
            "MEINS":"base_uom","XCHPF":"batch_management_indicator",
            "MHDHB":"total_shelf_life","MHDLP":"minimum_remaining_shelf_life",
            "IPRKZ":"shelf_life_period_indicator","TEMPB":"temperature_conditions",
            "RAUBE":"storage_conditions","TRAGR":"transportation_group",
            "BRGEW":"gross_weight","NTGEW":"net_weight","GEWEI":"weight_uom",
            "VOLUM":"volume","VOLEH":"volume_uom"
        })
        material = material.merge(x, on="material_id", how="left")

    # MLGN warehouse-level WM constraints.
    if not mlgn_s.empty:
        keep = ["MATNR"] + [c for c in [
            "LGBKZ","LTKZE","LTKZA","LHMG1","LHMG2","LHMG3",
            "LETY1","LETY2","LETY3","LVSME","KZZUL","BLOCK"
        ] if c in mlgn_s.columns]
        x = dedupe(mlgn_s[keep], ["MATNR"]).rename(columns={
            "MATNR":"material_id","LGBKZ":"storage_section_indicator",
            "LTKZE":"stock_removal_indicator","LTKZA":"stock_placement_indicator",
            "LHMG1":"wm_unit_1","LHMG2":"wm_unit_2","LHMG3":"wm_unit_3",
            "LETY1":"storage_unit_type_1","LETY2":"storage_unit_type_2",
            "LETY3":"storage_unit_type_3","LVSME":"wm_unit"
        })
        material = material.merge(x, on="material_id", how="left")

    # MARM summarized UOM/dimension alternatives rather than exploding material.
    if not marm_s.empty:
        uom_col = first_col(marm_s, ["MEINH"])
        if uom_col:
            uoms = (marm_s.groupby("MATNR")[uom_col]
                    .agg(lambda s: "|".join(sorted(set(x for x in clean(s) if x))))
                    .reset_index()
                    .rename(columns={"MATNR":"material_id", uom_col:"alternative_uoms"}))
            material = material.merge(uoms, on="material_id", how="left")

    # Derived material flags.
    if "batch_management_indicator" in material.columns:
        material["is_batch_managed"] = clean(material["batch_management_indicator"]).isin(
            ["X","1","Y","YES","TRUE"]
        )
    else:
        batch_mats = set(clean(mch1_s["MATNR"])) - {""} if "MATNR" in mch1_s.columns else set()
        material["is_batch_managed"] = material["material_id"].isin(batch_mats)

    tsl = pd.to_numeric(material.get("total_shelf_life", pd.Series(index=material.index)), errors="coerce")
    mrsl = pd.to_numeric(material.get("minimum_remaining_shelf_life", pd.Series(index=material.index)), errors="coerce")
    material["is_shelf_life_relevant"] = tsl.fillna(0).gt(0) | mrsl.fillna(0).gt(0)

    material.to_parquet(out / "material_profile.parquet", index=False)
    material.to_csv(out / "material_profile.csv", index=False)

    # ------------------------------------------------------------------
    # MATERIAL x STORAGE TYPE CONSTRAINT PROFILE from MLGT
    # ------------------------------------------------------------------
    if not mlgt_s.empty:
        keep = ["MATNR","LGTYP"] + [c for c in [
            "LGPME","MAMNG","LPMIN","LPMAX","LPKAP","KOBER","RDMNG"
        ] if c in mlgt_s.columns]
        material_storage = mlgt_s[keep].copy().rename(columns={
            "MATNR":"material_id","LGTYP":"storage_type",
            "LGPME":"storage_unit_uom","MAMNG":"max_storage_bin_qty",
            "LPMIN":"min_storage_qty","LPMAX":"max_storage_qty",
            "LPKAP":"replenishment_qty","KOBER":"picking_area",
            "RDMNG":"rounding_qty"
        })
        material_storage = material_storage.drop_duplicates()
    else:
        material_storage = pd.DataFrame(columns=["material_id","storage_type"])

    material_storage.to_parquet(out / "material_storage_constraints.parquet", index=False)
    material_storage.to_csv(out / "material_storage_constraints.csv", index=False)

    # ------------------------------------------------------------------
    # BATCH PROFILE
    # Keep expiry/manufacture dates when SAP extracts provide them.
    # ------------------------------------------------------------------
    batch_keys = []
    for d in [mch1_s, mcha_s, mchb_s, lqua]:
        if not d.empty and {"MATNR","CHARG"}.issubset(d.columns):
            k = d[["MATNR","CHARG"]].copy()
            k = k[(k["MATNR"] != "") & (k["CHARG"] != "")]
            batch_keys.append(k)

    batch = (
        pd.concat(batch_keys, ignore_index=True).drop_duplicates()
        if batch_keys else pd.DataFrame(columns=["MATNR","CHARG"])
    )
    batch = batch.rename(columns={"MATNR":"material_id","CHARG":"batch_id"})

    # Prefer MCHA then MCH1 for batch attributes.
    for source, prefix in [(mcha_s, "plant_batch"), (mch1_s, "batch")]:
        if source.empty or not {"MATNR","CHARG"}.issubset(source.columns):
            continue
        keep = ["MATNR","CHARG"] + [c for c in [
            "WERKS","VFDAT","HSDAT","LWEDT","ERSDA","LICHA","LIFNR"
        ] if c in source.columns]
        x = source[keep].copy()
        # If plant-specific source has many plants, keep all unique values aggregated.
        agg = {}
        for c in keep:
            if c not in ["MATNR","CHARG"]:
                agg[c] = lambda s: "|".join(sorted(set(x for x in clean(s) if x)))
        if agg:
            x = x.groupby(["MATNR","CHARG"], as_index=False).agg(agg)
            x = x.rename(columns={
                "MATNR":"material_id","CHARG":"batch_id",
                "VFDAT":f"{prefix}_expiration_date",
                "HSDAT":f"{prefix}_manufacture_date",
                "LWEDT":f"{prefix}_last_goods_receipt_date",
                "WERKS":f"{prefix}_plants",
                "LICHA":f"{prefix}_supplier_batch",
                "LIFNR":f"{prefix}_vendor"
            })
            batch = batch.merge(x, on=["material_id","batch_id"], how="left")

    batch["expiration_date"] = ""
    for c in ["plant_batch_expiration_date","batch_expiration_date"]:
        if c in batch.columns:
            mask = (clean(batch["expiration_date"]) == "") & (clean(batch[c]) != "")
            batch.loc[mask, "expiration_date"] = batch.loc[mask, c]

    batch["manufacture_date"] = ""
    for c in ["plant_batch_manufacture_date","batch_manufacture_date"]:
        if c in batch.columns:
            mask = (clean(batch["manufacture_date"]) == "") & (clean(batch[c]) != "")
            batch.loc[mask, "manufacture_date"] = batch.loc[mask, c]

    batch.to_parquet(out / "batch_profile.parquet", index=False)
    batch.to_csv(out / "batch_profile.csv", index=False)

    # ------------------------------------------------------------------
    # INVENTORY SEGMENT = canonicalized SAP quant.
    # A quant is a source-system inventory segment, not the product ontology.
    # ------------------------------------------------------------------
    inv = lqua.copy()
    rename = {
        "LQNUM":"source_inventory_segment_id",
        "LGNUM":"warehouse_id","LGTYP":"storage_type","LGPLA":"storage_bin",
        "MATNR":"material_id","CHARG":"batch_id",
        "BESTQ":"stock_category","SOBKZ":"special_stock_indicator",
        "SONUM":"special_stock_number","MEINS":"uom",
        "GESME":"total_quantity","VERME":"available_quantity",
        "EINME":"putaway_quantity","AUSME":"stock_removal_quantity"
    }
    inv = inv.rename(columns={k:v for k,v in rename.items() if k in inv.columns})

    if "source_inventory_segment_id" not in inv.columns:
        inv["source_inventory_segment_id"] = range(1, len(inv)+1)

    inv["inventory_segment_id"] = (
        a.warehouse + "-INV-" + clean(inv["source_inventory_segment_id"])
    )
    inv["source_system"] = "SAP_WM"
    inv["source_object"] = "LQUA"

    # Attach material flags.
    mkeep = [c for c in [
        "material_id","material_type","material_group","base_uom",
        "is_batch_managed","is_shelf_life_relevant",
        "stock_placement_indicator","stock_removal_indicator",
        "storage_section_indicator"
    ] if c in material.columns]
    inv = inv.merge(material[mkeep], on="material_id", how="left")

    # Attach batch expiry where available.
    if not batch.empty:
        bkeep = [c for c in [
            "material_id","batch_id","expiration_date","manufacture_date"
        ] if c in batch.columns]
        inv = inv.merge(batch[bkeep], on=["material_id","batch_id"], how="left")

    inv.to_parquet(out / "inventory_segment.parquet", index=False)
    inv.to_csv(out / "inventory_segment.csv", index=False)

    # ------------------------------------------------------------------
    # STORAGE TYPE + BIN CONSTRAINTS
    # ------------------------------------------------------------------
    storage = t301.copy()
    storage = storage.rename(columns={
        "LGNUM":"warehouse_id","LGTYP":"storage_type","LTYPT":"storage_type_text"
    })
    storage.to_parquet(out / "storage_type_constraints.parquet", index=False)
    storage.to_csv(out / "storage_type_constraints.csv", index=False)

    if not lagp.empty:
        bins = lagp.copy().rename(columns={
            "LGNUM":"warehouse_id","LGTYP":"storage_type","LGPLA":"storage_bin",
            "LGBER":"storage_section","LPTYP":"storage_bin_type",
            "MAXLE":"max_weight","GEWEI":"weight_uom"
        })
        bins["bin_id"] = (
            clean(bins["warehouse_id"]) + "|" +
            clean(bins["storage_type"]) + "|" +
            clean(bins["storage_bin"])
        )
    else:
        bins = pd.DataFrame(columns=[
            "warehouse_id","storage_type","storage_bin","bin_id"
        ])

    bins.to_parquet(out / "storage_bin_constraints.parquet", index=False)
    bins.to_csv(out / "storage_bin_constraints.csv", index=False)

    # ------------------------------------------------------------------
    # SLOT-ELIGIBILITY BASE: not a recommendation yet.
    # It states known facts and whether material/storage-type master exists.
    # ------------------------------------------------------------------
    if not inv.empty:
        slot_base = inv[[
            c for c in [
                "inventory_segment_id","material_id","batch_id",
                "warehouse_id","storage_type","storage_bin",
                "total_quantity","available_quantity",
                "material_type","is_batch_managed","is_shelf_life_relevant",
                "expiration_date","stock_placement_indicator",
                "stock_removal_indicator"
            ] if c in inv.columns
        ]].copy()

        mst_keys = set()
        if not material_storage.empty:
            mst_keys = set(
                clean(material_storage["material_id"]) + "|" +
                clean(material_storage["storage_type"])
            )

        slot_base["has_material_storage_type_master"] = (
            clean(slot_base["material_id"]) + "|" +
            clean(slot_base["storage_type"])
        ).isin(mst_keys)

        slot_base["constraint_status"] = "REQUIRES_RULE_EVALUATION"
        slot_base.to_parquet(out / "slotting_constraint_base.parquet", index=False)
        slot_base.to_csv(out / "slotting_constraint_base.csv", index=False)

    summary = {
        "warehouse": a.warehouse,
        "inventory_segments": len(inv),
        "inventory_materials": int(inv["material_id"].nunique()) if "material_id" in inv else 0,
        "material_profiles": len(material),
        "batch_profiles": len(batch),
        "material_storage_constraint_rows": len(material_storage),
        "storage_types": len(storage),
        "storage_bins": len(bins),
        "batch_managed_materials": int(material["is_batch_managed"].sum()) if "is_batch_managed" in material else 0,
        "shelf_life_relevant_materials": int(material["is_shelf_life_relevant"].sum()) if "is_shelf_life_relevant" in material else 0,
        "inventory_segments_with_expiry": int((clean(inv["expiration_date"]) != "").sum()) if "expiration_date" in inv else 0,
        "principles": [
            "SAP Quant is mapped to canonical InventorySegment; Quant is not the cross-WMS ontology.",
            "Material/storage constraints are facts from master data, not optimizer recommendations.",
            "Shelf-life and batch attributes are preserved for later FIFO/FEFO rule evaluation.",
            "No slot move is considered legal until storage/material/bin constraints are evaluated."
        ],
        "outputs": {
            "inventory_segment": str(out / "inventory_segment.parquet"),
            "material_profile": str(out / "material_profile.parquet"),
            "batch_profile": str(out / "batch_profile.parquet"),
            "material_storage_constraints": str(out / "material_storage_constraints.parquet"),
            "storage_type_constraints": str(out / "storage_type_constraints.parquet"),
            "storage_bin_constraints": str(out / "storage_bin_constraints.parquet"),
            "slotting_constraint_base": str(out / "slotting_constraint_base.parquet")
        }
    }

    (out / "inventory_model_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    print("\nSTEP 46 COMPLETE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
