from __future__ import annotations

from pathlib import Path
import argparse, json, time
import pandas as pd
import pyarrow.parquet as pq


def clean(s):
    return s.fillna("").astype(str).str.strip()


def read_cols(path: Path, wanted):
    if not path.exists():
        print(f"WARNING: missing {path}", flush=True)
        return pd.DataFrame()
    schema = set(pq.ParquetFile(path).schema.names)
    cols = [c for c in wanted if c in schema]
    t = time.perf_counter()
    d = pd.read_parquet(path, columns=cols)
    print(f"  {path.stem:<8} {len(d):>12,} rows {len(cols):>3} cols {time.perf_counter()-t:>5.1f}s", flush=True)
    return d


def parse_date(s):
    # Handles Excel-export strings, timestamps, and SAP-style YYYYMMDD.
    x = clean(s)
    y = pd.to_datetime(x, errors="coerce")
    mask = y.isna() & x.str.fullmatch(r"\d{8}", na=False)
    if mask.any():
        y.loc[mask] = pd.to_datetime(x.loc[mask], format="%Y%m%d", errors="coerce")
    return y


def aggregate_batch(df, keys, cols):
    if df.empty:
        return pd.DataFrame()
    keep = [c for c in cols if c in df.columns]
    if not keep:
        return pd.DataFrame()
    # For a material/batch/plant key, use first nonblank value.
    def first_nonblank(s):
        z = clean(s)
        z = z[z != ""]
        return z.iloc[0] if len(z) else ""
    return df.groupby(keys, as_index=False)[keep].agg(first_nonblank)


def main():
    ap = argparse.ArgumentParser(description="Step 46 v3 - PA2 canonical inventory with real LQUA headers and FIFO/FEFO.")
    ap.add_argument("--staging-dir", default=r"work\PA2\production\staging")
    ap.add_argument("--warehouse", default="PA2")
    ap.add_argument("--output-dir", default=r"work\PA2\production\canonical\inventory")
    ap.add_argument("--existing-bin-model", default=r"work\PA2\20260101_20260801\lanes\lane_bin_map.csv")
    a = ap.parse_args()

    staging, out = Path(a.staging_dir), Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()

    print("1) LQUA: current PA2 inventory...", flush=True)
    lqua = read_cols(staging/"LQUA.parquet", [
        "LGNUM","LQNUM","MATNR","WERKS","CHARG","LGTYP","LGPLA","LGORT",
        "Stock Category","Special Stock","Special Stock Number",
        "Putaway block","Stock Removal Block","Current stock plcmnt","Current Stk Removal",
        "Inventory Active","Blocking reason","Certificate Number",
        "Last movement","Time","Document no. of last stock change",
        "Last stock placement","Time.1","Last stock removal","Time.2","Last addtn to stock",
        "WDATU","WENUM","WEPOS","Storage Unit Type","Base Unit of Measure",
        "Total Stock","Available stock","Stock for putaway","Pick quantity",
        "Weight","Weight unit","TR Number","Storage Unit","Inspection Lot",
        "SLED/BBD","Cap.usage quant","Picking Area","GR data initial",
        "Transfer quantity","Ind. HU quant","VBELN","POSNR","Last inventory","Stock Segment"
    ])
    for c in ["LGNUM","LQNUM","MATNR","WERKS","CHARG","LGTYP","LGPLA","LGORT"]:
        if c in lqua: lqua[c] = clean(lqua[c])
    if "LGNUM" in lqua:
        lqua = lqua[lqua["LGNUM"] == a.warehouse].copy()

    materials = set(clean(lqua["MATNR"])) - {""}
    plants = set(clean(lqua["WERKS"])) - {""} if "WERKS" in lqua else set()
    batch_pairs = set(zip(clean(lqua["MATNR"]), clean(lqua["CHARG"]))) if "CHARG" in lqua else set()
    batch_pairs = {(m,b) for m,b in batch_pairs if m and b}
    print(f"   quants={len(lqua):,}; materials={len(materials):,}; batch pairs={len(batch_pairs):,}", flush=True)

    print("\n2) Material/WM masters...", flush=True)
    mara = read_cols(staging/"MARA.parquet", [
        "MATNR","MTART","MATKL","MEINS","XCHPF","MHDHB","MHDLP","MHDRZ","IPRKZ",
        "TEMPB","RAUBE","TRAGR","BRGEW","NTGEW","GEWEI","VOLUM","VOLEH"
    ])
    if not mara.empty:
        mara["MATNR"] = clean(mara["MATNR"]); mara = mara[mara["MATNR"].isin(materials)].copy()

    marm = read_cols(staging/"MARM.parquet", ["MATNR","MEINH","UMREZ","UMREN","LAENG","BREIT","HOEHE","MEABM","VOLUM","VOLEH","BRGEW","GEWEI"])
    if not marm.empty:
        marm["MATNR"] = clean(marm["MATNR"]); marm = marm[marm["MATNR"].isin(materials)].copy()

    mlgn = read_cols(staging/"MLGN.parquet", ["MATNR","LGNUM","LGBKZ","LTKZE","LTKZA","LVSME","LETY1","LETY2","LETY3"])
    if not mlgn.empty:
        mlgn["MATNR"], mlgn["LGNUM"] = clean(mlgn["MATNR"]), clean(mlgn["LGNUM"])
        mlgn = mlgn[(mlgn["LGNUM"] == a.warehouse) & mlgn["MATNR"].isin(materials)].copy()

    mlgt = read_cols(staging/"MLGT.parquet", ["MATNR","LGNUM","LGTYP","LGPLA","LPMAX","LPMIN","MAMNG","NSMNG","KOBER","RDMNG","LGPME","LPKAP"])
    if not mlgt.empty:
        mlgt["MATNR"], mlgt["LGNUM"] = clean(mlgt["MATNR"]), clean(mlgt["LGNUM"])
        mlgt = mlgt[(mlgt["LGNUM"] == a.warehouse) & mlgt["MATNR"].isin(materials)].copy()

    t301 = read_cols(staging/"T301.parquet", ["LGNUM","LGTYP","LTYPT"])
    if not t301.empty:
        t301["LGNUM"] = clean(t301["LGNUM"]); t301 = t301[t301["LGNUM"] == a.warehouse].copy()

    print("\n3) MCHA/MCH1: batch/SLED fallback...", flush=True)
    mcha = read_cols(staging/"MCHA.parquet", ["MATNR","WERKS","CHARG","VFDAT","HSDAT","LWEDT","LIFNR","LICHA"])
    if not mcha.empty:
        for c in ["MATNR","WERKS","CHARG"]: mcha[c] = clean(mcha[c])
        # Vectorized scoping before grouping.
        mcha = mcha[mcha["MATNR"].isin(materials)].copy()
        if plants: mcha = mcha[mcha["WERKS"].isin(plants)].copy()
        if batch_pairs:
            key = mcha["MATNR"] + "\x1f" + mcha["CHARG"]
            wanted = {m+"\x1f"+b for m,b in batch_pairs}
            mcha = mcha[key.isin(wanted)].copy()
        print(f"   scoped MCHA={len(mcha):,}", flush=True)

    mch1 = read_cols(staging/"MCH1.parquet", ["MATNR","CHARG","VFDAT","HSDAT","LWEDT","LIFNR","LICHA"])
    if not mch1.empty:
        mch1["MATNR"], mch1["CHARG"] = clean(mch1["MATNR"]), clean(mch1["CHARG"])
        mch1 = mch1[mch1["MATNR"].isin(materials)].copy()
        if batch_pairs:
            key = mch1["MATNR"] + "\x1f" + mch1["CHARG"]
            wanted = {m+"\x1f"+b for m,b in batch_pairs}
            mch1 = mch1[key.isin(wanted)].copy()
        print(f"   scoped MCH1={len(mch1):,}", flush=True)

    print("\n4) MaterialProfile...", flush=True)
    material = pd.DataFrame({"material_id": sorted(materials)})
    if not mara.empty:
        x = mara.drop_duplicates("MATNR").rename(columns={
            "MATNR":"material_id","MTART":"material_type","MATKL":"material_group","MEINS":"base_uom",
            "XCHPF":"batch_management_indicator","MHDHB":"total_shelf_life",
            "MHDLP":"minimum_remaining_shelf_life","MHDRZ":"minimum_remaining_shelf_life_alt",
            "IPRKZ":"shelf_life_period_indicator","TEMPB":"temperature_conditions",
            "RAUBE":"storage_conditions","TRAGR":"transportation_group"
        })
        material = material.merge(x, on="material_id", how="left")
    if not mlgn.empty:
        x = mlgn.drop_duplicates("MATNR").rename(columns={
            "MATNR":"material_id","LGBKZ":"storage_section_indicator",
            "LTKZE":"stock_removal_indicator","LTKZA":"stock_placement_indicator","LVSME":"wm_unit"
        })
        material = material.merge(x[[c for c in x.columns if c != "LGNUM"]], on="material_id", how="left")
    if "batch_management_indicator" in material:
        material["is_batch_managed"] = clean(material["batch_management_indicator"]).isin(["X","1","Y","YES","TRUE"])
    else:
        material["is_batch_managed"] = material["material_id"].isin({m for m,_ in batch_pairs})
    tsl = pd.to_numeric(material.get("total_shelf_life", pd.Series(index=material.index)), errors="coerce").fillna(0)
    mrsl = pd.to_numeric(material.get("minimum_remaining_shelf_life", pd.Series(index=material.index)), errors="coerce").fillna(0)
    material["is_shelf_life_relevant"] = (tsl > 0) | (mrsl > 0)
    material.to_parquet(out/"material_profile.parquet", index=False)
    material.to_csv(out/"material_profile.csv", index=False)

    print("5) BatchProfile...", flush=True)
    bp = pd.DataFrame(sorted(batch_pairs), columns=["material_id","batch_id"])
    if not mcha.empty:
        x = aggregate_batch(mcha, ["MATNR","CHARG"], ["VFDAT","HSDAT","LWEDT","LIFNR","LICHA"])
        x = x.rename(columns={"MATNR":"material_id","CHARG":"batch_id","VFDAT":"mcha_expiration_date",
                              "HSDAT":"mcha_manufacture_date","LWEDT":"mcha_last_gr_date",
                              "LIFNR":"vendor","LICHA":"supplier_batch"})
        bp = bp.merge(x, on=["material_id","batch_id"], how="left")
    if not mch1.empty:
        x = aggregate_batch(mch1, ["MATNR","CHARG"], ["VFDAT","HSDAT","LWEDT"])
        x = x.rename(columns={"MATNR":"material_id","CHARG":"batch_id","VFDAT":"mch1_expiration_date",
                              "HSDAT":"mch1_manufacture_date","LWEDT":"mch1_last_gr_date"})
        bp = bp.merge(x, on=["material_id","batch_id"], how="left")
    bp.to_parquet(out/"batch_profile.parquet", index=False)
    bp.to_csv(out/"batch_profile.csv", index=False)

    print("6) InventorySegment + FIFO/FEFO resolution...", flush=True)
    rename = {
        "LQNUM":"source_inventory_segment_id","LGNUM":"warehouse_id","MATNR":"material_id",
        "WERKS":"plant","CHARG":"batch_id","LGTYP":"storage_type","LGPLA":"storage_bin","LGORT":"storage_location",
        "Stock Category":"stock_category","Special Stock":"special_stock_indicator",
        "Special Stock Number":"special_stock_number","Putaway block":"putaway_block",
        "Stock Removal Block":"stock_removal_block","Current stock plcmnt":"current_stock_placement",
        "Current Stk Removal":"current_stock_removal","Inventory Active":"inventory_active",
        "Blocking reason":"blocking_reason","Last movement":"last_movement_date",
        "Document no. of last stock change":"last_stock_change_document",
        "Last stock placement":"last_stock_placement_date","Last stock removal":"last_stock_removal_date",
        "Last addtn to stock":"last_stock_addition_date","WDATU":"quant_gr_date",
        "Storage Unit Type":"storage_unit_type","Base Unit of Measure":"uom",
        "Total Stock":"total_quantity","Available stock":"available_quantity",
        "Stock for putaway":"putaway_quantity","Pick quantity":"pick_quantity",
        "Weight":"weight","Weight unit":"weight_uom","Storage Unit":"storage_unit_id",
        "SLED/BBD":"quant_sled_bbd","Cap.usage quant":"capacity_usage",
        "Picking Area":"picking_area","GR data initial":"initial_gr_data",
        "Transfer quantity":"transfer_quantity","Ind. HU quant":"hu_quant_indicator",
        "VBELN":"delivery","POSNR":"delivery_item","Stock Segment":"stock_segment"
    }
    inv = lqua.rename(columns=rename).copy()
    inv["inventory_segment_id"] = a.warehouse + "-INV-" + clean(inv["source_inventory_segment_id"])
    inv["source_system"], inv["source_object"] = "SAP_WM", "LQUA"

    # Join material profile.
    mcols = [c for c in ["material_id","material_type","material_group","base_uom","is_batch_managed",
                          "is_shelf_life_relevant","stock_placement_indicator","stock_removal_indicator",
                          "storage_section_indicator"] if c in material.columns]
    inv = inv.merge(material[mcols], on="material_id", how="left")

    # Plant-specific MCHA lookup first.
    if not mcha.empty:
        mx = aggregate_batch(mcha, ["MATNR","CHARG","WERKS"], ["VFDAT","HSDAT","LWEDT"])
        mx = mx.rename(columns={"MATNR":"material_id","CHARG":"batch_id","WERKS":"plant",
                                "VFDAT":"mcha_vfdat","HSDAT":"mcha_hsdat","LWEDT":"mcha_lwedt"})
        inv = inv.merge(mx, on=["material_id","batch_id","plant"], how="left")
    else:
        inv["mcha_vfdat"] = ""

    if not mch1.empty:
        gx = aggregate_batch(mch1, ["MATNR","CHARG"], ["VFDAT","HSDAT","LWEDT"])
        gx = gx.rename(columns={"MATNR":"material_id","CHARG":"batch_id",
                                "VFDAT":"mch1_vfdat","HSDAT":"mch1_hsdat","LWEDT":"mch1_lwedt"})
        inv = inv.merge(gx, on=["material_id","batch_id"], how="left")
    else:
        inv["mch1_vfdat"] = ""

    # FEFO precedence: quant SLED -> plant batch VFDAT -> general batch VFDAT.
    q = clean(inv["quant_sled_bbd"]) if "quant_sled_bbd" in inv else pd.Series("", index=inv.index)
    m = clean(inv["mcha_vfdat"]) if "mcha_vfdat" in inv else pd.Series("", index=inv.index)
    g = clean(inv["mch1_vfdat"]) if "mch1_vfdat" in inv else pd.Series("", index=inv.index)

    inv["fefo_expiration_date_raw"] = q
    inv["fefo_expiration_source"] = ""
    mask = q != ""; inv.loc[mask, "fefo_expiration_source"] = "LQUA_SLED_BBD"
    mask2 = (q == "") & (m != "")
    inv.loc[mask2, "fefo_expiration_date_raw"] = m.loc[mask2]
    inv.loc[mask2, "fefo_expiration_source"] = "MCHA_VFDAT"
    mask3 = (q == "") & (m == "") & (g != "")
    inv.loc[mask3, "fefo_expiration_date_raw"] = g.loc[mask3]
    inv.loc[mask3, "fefo_expiration_source"] = "MCH1_VFDAT"
    inv["fefo_expiration_date"] = parse_date(inv["fefo_expiration_date_raw"])

    # FIFO precedence: WDATU -> last placement -> last movement.
    w = clean(inv["quant_gr_date"]) if "quant_gr_date" in inv else pd.Series("", index=inv.index)
    p = clean(inv["last_stock_placement_date"]) if "last_stock_placement_date" in inv else pd.Series("", index=inv.index)
    lm = clean(inv["last_movement_date"]) if "last_movement_date" in inv else pd.Series("", index=inv.index)
    inv["fifo_date_raw"] = w
    inv["fifo_date_source"] = ""
    mask = w != ""; inv.loc[mask, "fifo_date_source"] = "LQUA_WDATU"
    mask2 = (w == "") & (p != "")
    inv.loc[mask2, "fifo_date_raw"] = p.loc[mask2]
    inv.loc[mask2, "fifo_date_source"] = "LQUA_LAST_STOCK_PLACEMENT"
    mask3 = (w == "") & (p == "") & (lm != "")
    inv.loc[mask3, "fifo_date_raw"] = lm.loc[mask3]
    inv.loc[mask3, "fifo_date_source"] = "LQUA_LAST_MOVEMENT"
    inv["fifo_date"] = parse_date(inv["fifo_date_raw"])

    inv["rotation_policy"] = "FIFO"
    # FEFO only where we have a resolved expiration date. Policy applicability can be refined in Step 47.
    inv.loc[inv["fefo_expiration_date"].notna(), "rotation_policy"] = "FEFO"

    inv.to_parquet(out/"inventory_segment.parquet", index=False)
    inv.to_csv(out/"inventory_segment.csv", index=False)

    print("7) Constraint bases...", flush=True)
    ms = mlgt.rename(columns={"MATNR":"material_id","LGTYP":"storage_type","LGPLA":"fixed_bin",
                              "LPMAX":"maximum_bin_quantity","LPMIN":"minimum_bin_quantity",
                              "MAMNG":"control_quantity","NSMNG":"replenishment_quantity",
                              "KOBER":"picking_area_master","RDMNG":"rounding_quantity",
                              "LGPME":"storage_uom","LPKAP":"replenishment_quantity_alt"}).copy()
    ms.to_parquet(out/"material_storage_constraints.parquet", index=False)
    ms.to_csv(out/"material_storage_constraints.csv", index=False)

    st = t301.rename(columns={"LGNUM":"warehouse_id","LGTYP":"storage_type","LTYPT":"storage_type_text"}).copy()
    st.to_parquet(out/"storage_type_constraints.parquet", index=False)
    st.to_csv(out/"storage_type_constraints.csv", index=False)

    slotcols = [c for c in [
        "inventory_segment_id","material_id","batch_id","plant","warehouse_id","storage_type","storage_bin",
        "storage_location","total_quantity","available_quantity","putaway_quantity","pick_quantity",
        "storage_unit_id","stock_category","putaway_block","stock_removal_block","picking_area",
        "fifo_date","fifo_date_source","fefo_expiration_date","fefo_expiration_source","rotation_policy",
        "material_type","is_batch_managed","is_shelf_life_relevant",
        "stock_placement_indicator","stock_removal_indicator"
    ] if c in inv.columns]
    slot = inv[slotcols].copy()
    keys = set(clean(ms["material_id"])+"|"+clean(ms["storage_type"])) if not ms.empty else set()
    slot["has_material_storage_type_master"] = (clean(slot["material_id"])+"|"+clean(slot["storage_type"])).isin(keys)
    slot["constraint_status"] = "REQUIRES_RULE_EVALUATION"
    slot.to_parquet(out/"slotting_constraint_base.parquet", index=False)
    slot.to_csv(out/"slotting_constraint_base.csv", index=False)

    summary = {
        "warehouse": a.warehouse,
        "runtime_seconds": round(time.perf_counter()-started, 2),
        "inventory_segments": len(inv),
        "inventory_materials": int(inv["material_id"].nunique()),
        "batch_profiles": len(bp),
        "fifo": {
            "resolved_segments": int(inv["fifo_date"].notna().sum()),
            "coverage_pct": round(inv["fifo_date"].notna().mean()*100, 2),
            "source_counts": inv["fifo_date_source"].value_counts(dropna=False).to_dict()
        },
        "fefo": {
            "resolved_segments": int(inv["fefo_expiration_date"].notna().sum()),
            "coverage_pct": round(inv["fefo_expiration_date"].notna().mean()*100, 2),
            "source_counts": inv["fefo_expiration_source"].value_counts(dropna=False).to_dict(),
            "note": "Resolved expiry does not by itself prove FEFO business policy; Step 47 evaluates applicability."
        },
        "lqua_operational_coverage": {
            "sled_bbd": int((clean(inv["quant_sled_bbd"])!="").sum()) if "quant_sled_bbd" in inv else 0,
            "last_movement": int((clean(inv["last_movement_date"])!="").sum()) if "last_movement_date" in inv else 0,
            "last_stock_placement": int((clean(inv["last_stock_placement_date"])!="").sum()) if "last_stock_placement_date" in inv else 0,
            "last_stock_removal": int((clean(inv["last_stock_removal_date"])!="").sum()) if "last_stock_removal_date" in inv else 0,
            "last_stock_addition": int((clean(inv["last_stock_addition_date"])!="").sum()) if "last_stock_addition_date" in inv else 0
        },
        "lagp_strategy": {
            "action":"REUSE_EXISTING_PA2_BIN_MODEL",
            "step46_reloads_lagp":False,
            "existing_bin_model_reference":a.existing_bin_model
        },
        "outputs": {
            "inventory_segment": str(out/"inventory_segment.parquet"),
            "material_profile": str(out/"material_profile.parquet"),
            "batch_profile": str(out/"batch_profile.parquet"),
            "material_storage_constraints": str(out/"material_storage_constraints.parquet"),
            "storage_type_constraints": str(out/"storage_type_constraints.parquet"),
            "slotting_constraint_base": str(out/"slotting_constraint_base.parquet")
        }
    }
    (out/"inventory_model_summary_v3.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print("\nSTEP 46 V3 COMPLETE")
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
