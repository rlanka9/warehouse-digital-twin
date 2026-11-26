from __future__ import annotations

from pathlib import Path
import argparse
import json
import time
import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()


def read_parquet_columns(path: Path, wanted: list[str]) -> pd.DataFrame:
    if not path.exists():
        print(f"  WARNING: missing {path}", flush=True)
        return pd.DataFrame()

    # Read schema cheaply first, then only existing requested columns.
    import pyarrow.parquet as pq

    schema_cols = set(pq.ParquetFile(path).schema.names)
    cols = [c for c in wanted if c in schema_cols]

    if not cols:
        print(f"  WARNING: none of requested columns exist in {path.name}", flush=True)
        return pd.DataFrame()

    t0 = time.perf_counter()
    df = pd.read_parquet(path, columns=cols)
    print(
        f"  {path.stem:<8} {len(df):>12,} rows "
        f"{len(cols):>3} cols  {time.perf_counter()-t0:>6.1f}s",
        flush=True,
    )
    return df


def scope_material(df: pd.DataFrame, materials: set[str]) -> pd.DataFrame:
    if df.empty or "MATNR" not in df.columns:
        return df
    s = clean(df["MATNR"])
    return df[s.isin(materials)].copy()


def aggregate_strings(df, keys, columns):
    if df.empty:
        return pd.DataFrame()

    agg = {}
    for c in columns:
        if c in df.columns:
            agg[c] = lambda s: "|".join(
                sorted(set(x for x in clean(s) if x))
            )

    if not agg:
        return pd.DataFrame()

    return df.groupby(keys, as_index=False).agg(agg)


def main():
    p = argparse.ArgumentParser(
        description="Step 46 v2: fast canonical inventory/material/batch model for PA2."
    )
    p.add_argument(
        "--staging-dir",
        default=r"work\PA2\production\staging",
    )
    p.add_argument("--warehouse", default="PA2")
    p.add_argument(
        "--output-dir",
        default=r"work\PA2\production\canonical\inventory",
    )
    p.add_argument(
        "--existing-bin-model",
        default=r"work\PA2\20260101_20260801\lanes\lane_bin_map.csv",
        help="Reference only; Step 46 does not reload/rebuild LAGP.",
    )
    p.add_argument(
        "--include-mchb",
        action="store_true",
        help="Optional. MCHB is skipped by default because LQUA is the WM inventory source.",
    )
    args = p.parse_args()

    staging = Path(args.staging_dir)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()

    # ------------------------------------------------------------------
    # 1) LQUA FIRST: defines current PA2 inventory universe
    # ------------------------------------------------------------------
    print("1) Loading PA2 current inventory (LQUA)...", flush=True)

    lqua = read_parquet_columns(
        staging / "LQUA.parquet",
        [
            "LGNUM","LQNUM","LGTYP","LGPLA","MATNR","WERKS","CHARG",
            "BESTQ","SOBKZ","SONUM","MEINS",
            "GESME","VERME","EINME","AUSME","LENUM","WDATU",
        ],
    )

    for c in ["LGNUM","LQNUM","LGTYP","LGPLA","MATNR","WERKS","CHARG"]:
        if c in lqua.columns:
            lqua[c] = clean(lqua[c])

    if "LGNUM" in lqua.columns:
        lqua = lqua[lqua["LGNUM"] == args.warehouse].copy()

    materials = set(clean(lqua["MATNR"])) - {""}
    batch_pairs = set()

    if {"MATNR","CHARG"}.issubset(lqua.columns):
        batch_pairs = set(
            zip(
                clean(lqua["MATNR"]),
                clean(lqua["CHARG"]),
            )
        )
        batch_pairs = {
            (m, b)
            for m, b in batch_pairs
            if m and b
        }

    print(
        f"   PA2 inventory segments: {len(lqua):,}\n"
        f"   PA2 materials:          {len(materials):,}\n"
        f"   PA2 material/batches:   {len(batch_pairs):,}",
        flush=True,
    )

    # ------------------------------------------------------------------
    # 2) Minimal material/master reads
    # ------------------------------------------------------------------
    print("\n2) Loading material/master data (selected columns only)...", flush=True)

    mara = read_parquet_columns(
        staging / "MARA.parquet",
        [
            "MATNR","MTART","MATKL","MEINS","XCHPF",
            "MHDHB","MHDLP","MHDRZ","IPRKZ",
            "TEMPB","RAUBE","TRAGR",
            "BRGEW","NTGEW","GEWEI","VOLUM","VOLEH",
        ],
    )
    mara = scope_material(mara, materials)

    marm = read_parquet_columns(
        staging / "MARM.parquet",
        [
            "MATNR","MEINH","UMREZ","UMREN",
            "LAENG","BREIT","HOEHE","MEABM",
            "VOLUM","VOLEH","BRGEW","GEWEI",
        ],
    )
    marm = scope_material(marm, materials)

    mlgn = read_parquet_columns(
        staging / "MLGN.parquet",
        [
            "MATNR","LGNUM","LGBKZ","LTKZE","LTKZA",
            "LHMG1","LHMG2","LHMG3",
            "LETY1","LETY2","LETY3",
            "LVSME","KZZUL","BLOCK",
        ],
    )
    if not mlgn.empty and "LGNUM" in mlgn.columns:
        mlgn["LGNUM"] = clean(mlgn["LGNUM"])
        mlgn = mlgn[mlgn["LGNUM"] == args.warehouse].copy()
    mlgn = scope_material(mlgn, materials)

    mlgt = read_parquet_columns(
        staging / "MLGT.parquet",
        [
            "MATNR","LGNUM","LGTYP","LGPLA",
            "LPMAX","LPMIN","MAMNG","NSMNG",
            "KOBER","RDMNG","LGPME","LPKAP",
        ],
    )
    if not mlgt.empty and "LGNUM" in mlgt.columns:
        mlgt["LGNUM"] = clean(mlgt["LGNUM"])
        mlgt = mlgt[mlgt["LGNUM"] == args.warehouse].copy()
    mlgt = scope_material(mlgt, materials)

    t301 = read_parquet_columns(
        staging / "T301.parquet",
        ["LGNUM","LGTYP","LTYPT"],
    )
    if not t301.empty and "LGNUM" in t301.columns:
        t301["LGNUM"] = clean(t301["LGNUM"])
        t301 = t301[t301["LGNUM"] == args.warehouse].copy()

    # ------------------------------------------------------------------
    # 3) Batch enrichment: minimal columns, then immediately scope
    # ------------------------------------------------------------------
    print("\n3) Loading batch shelf-life data (minimal columns only)...", flush=True)

    mch1 = read_parquet_columns(
        staging / "MCH1.parquet",
        ["MATNR","CHARG","VFDAT","HSDAT","LWEDT","ERSDA","LICHA","LIFNR"],
    )
    mch1 = scope_material(mch1, materials)

    mcha = read_parquet_columns(
        staging / "MCHA.parquet",
        ["MATNR","WERKS","CHARG","VFDAT","HSDAT","LWEDT","ERSDA","LICHA","LIFNR"],
    )
    mcha = scope_material(mcha, materials)

    # Further reduce batch tables to batches actually present in current LQUA.
    if batch_pairs:
        if {"MATNR","CHARG"}.issubset(mch1.columns):
            pairs = list(zip(clean(mch1["MATNR"]), clean(mch1["CHARG"])))
            mask = pd.Series(
                [(m, b) in batch_pairs for m, b in pairs],
                index=mch1.index,
            )
            mch1 = mch1[mask].copy()

        if {"MATNR","CHARG"}.issubset(mcha.columns):
            pairs = list(zip(clean(mcha["MATNR"]), clean(mcha["CHARG"])))
            mask = pd.Series(
                [(m, b) in batch_pairs for m, b in pairs],
                index=mcha.index,
            )
            mcha = mcha[mask].copy()

    print(
        f"   Scoped MCH1 rows: {len(mch1):,}\n"
        f"   Scoped MCHA rows: {len(mcha):,}",
        flush=True,
    )

    mchb = pd.DataFrame()
    if args.include_mchb:
        print("\n   Optional MCHB requested...", flush=True)
        mchb = read_parquet_columns(
            staging / "MCHB.parquet",
            ["MATNR","WERKS","LGORT","CHARG","CLABS","CINSM","CSPEM"],
        )
        mchb = scope_material(mchb, materials)

    # ------------------------------------------------------------------
    # 4) MaterialProfile
    # ------------------------------------------------------------------
    print("\n4) Building canonical profiles...", flush=True)

    material = pd.DataFrame({"material_id": sorted(materials)})

    if not mara.empty:
        mara = mara.copy()
        mara["MATNR"] = clean(mara["MATNR"])
        mara = mara.drop_duplicates("MATNR", keep="first")

        rename = {
            "MATNR":"material_id",
            "MTART":"material_type",
            "MATKL":"material_group",
            "MEINS":"base_uom",
            "XCHPF":"batch_management_indicator",
            "MHDHB":"total_shelf_life",
            "MHDLP":"minimum_remaining_shelf_life",
            "MHDRZ":"minimum_remaining_shelf_life_alt",
            "IPRKZ":"shelf_life_period_indicator",
            "TEMPB":"temperature_conditions",
            "RAUBE":"storage_conditions",
            "TRAGR":"transportation_group",
            "BRGEW":"gross_weight",
            "NTGEW":"net_weight",
            "GEWEI":"weight_uom",
            "VOLUM":"volume",
            "VOLEH":"volume_uom",
        }

        keep = [c for c in rename if c in mara.columns]
        material = material.merge(
            mara[keep].rename(columns=rename),
            on="material_id",
            how="left",
        )

    if not mlgn.empty:
        mlgn = mlgn.copy()
        mlgn["MATNR"] = clean(mlgn["MATNR"])
        mlgn = mlgn.drop_duplicates("MATNR", keep="first")

        rename = {
            "MATNR":"material_id",
            "LGBKZ":"storage_section_indicator",
            "LTKZE":"stock_removal_indicator",
            "LTKZA":"stock_placement_indicator",
            "LVSME":"wm_unit",
            "LETY1":"storage_unit_type_1",
            "LETY2":"storage_unit_type_2",
            "LETY3":"storage_unit_type_3",
        }

        keep = [c for c in rename if c in mlgn.columns]
        material = material.merge(
            mlgn[keep].rename(columns=rename),
            on="material_id",
            how="left",
        )

    if not marm.empty and {"MATNR","MEINH"}.issubset(marm.columns):
        uoms = (
            marm.assign(
                MATNR=clean(marm["MATNR"]),
                MEINH=clean(marm["MEINH"]),
            )
            .groupby("MATNR")["MEINH"]
            .agg(lambda s: "|".join(sorted(set(x for x in s if x))))
            .reset_index()
            .rename(columns={
                "MATNR":"material_id",
                "MEINH":"alternative_uoms",
            })
        )
        material = material.merge(uoms, on="material_id", how="left")

    if "batch_management_indicator" in material.columns:
        material["is_batch_managed"] = (
            clean(material["batch_management_indicator"])
            .isin(["X","1","Y","YES","TRUE"])
        )
    else:
        batch_mats = {m for m, _ in batch_pairs}
        material["is_batch_managed"] = material["material_id"].isin(batch_mats)

    tsl = pd.to_numeric(
        material.get("total_shelf_life", pd.Series(index=material.index)),
        errors="coerce",
    ).fillna(0)

    mrsl = pd.to_numeric(
        material.get("minimum_remaining_shelf_life", pd.Series(index=material.index)),
        errors="coerce",
    ).fillna(0)

    material["is_shelf_life_relevant"] = (tsl > 0) | (mrsl > 0)

    material.to_parquet(out / "material_profile.parquet", index=False)
    material.to_csv(out / "material_profile.csv", index=False)

    # ------------------------------------------------------------------
    # 5) BatchProfile
    # ------------------------------------------------------------------
    batch = pd.DataFrame(
        sorted(batch_pairs),
        columns=["material_id","batch_id"],
    )

    if not mcha.empty:
        x = aggregate_strings(
            mcha,
            ["MATNR","CHARG"],
            ["WERKS","VFDAT","HSDAT","LWEDT","LICHA","LIFNR"],
        )
        if not x.empty:
            x = x.rename(columns={
                "MATNR":"material_id",
                "CHARG":"batch_id",
                "WERKS":"plants",
                "VFDAT":"expiration_date",
                "HSDAT":"manufacture_date",
                "LWEDT":"last_goods_receipt_date",
                "LICHA":"supplier_batch",
                "LIFNR":"vendor",
            })
            batch = batch.merge(x, on=["material_id","batch_id"], how="left")

    if not mch1.empty:
        x = aggregate_strings(
            mch1,
            ["MATNR","CHARG"],
            ["VFDAT","HSDAT","LWEDT","LICHA","LIFNR"],
        )
        if not x.empty:
            x = x.rename(columns={
                "MATNR":"material_id",
                "CHARG":"batch_id",
                "VFDAT":"expiration_date_mch1",
                "HSDAT":"manufacture_date_mch1",
                "LWEDT":"last_goods_receipt_date_mch1",
                "LICHA":"supplier_batch_mch1",
                "LIFNR":"vendor_mch1",
            })
            batch = batch.merge(x, on=["material_id","batch_id"], how="left")

    # Fallback from MCH1 if MCHA field blank.
    for target, fallback in [
        ("expiration_date","expiration_date_mch1"),
        ("manufacture_date","manufacture_date_mch1"),
        ("last_goods_receipt_date","last_goods_receipt_date_mch1"),
    ]:
        if target not in batch.columns:
            batch[target] = ""
        if fallback in batch.columns:
            mask = (clean(batch[target]) == "") & (clean(batch[fallback]) != "")
            batch.loc[mask, target] = batch.loc[mask, fallback]

    batch.to_parquet(out / "batch_profile.parquet", index=False)
    batch.to_csv(out / "batch_profile.csv", index=False)

    # ------------------------------------------------------------------
    # 6) InventorySegment = SAP Quant mapped to neutral canonical object
    # ------------------------------------------------------------------
    inv = lqua.rename(columns={
        "LQNUM":"source_inventory_segment_id",
        "LGNUM":"warehouse_id",
        "LGTYP":"storage_type",
        "LGPLA":"storage_bin",
        "MATNR":"material_id",
        "CHARG":"batch_id",
        "BESTQ":"stock_category",
        "SOBKZ":"special_stock_indicator",
        "SONUM":"special_stock_number",
        "MEINS":"uom",
        "GESME":"total_quantity",
        "VERME":"available_quantity",
        "LENUM":"storage_unit_id",
        "WDATU":"goods_receipt_date",
    }).copy()

    inv["inventory_segment_id"] = (
        args.warehouse
        + "-INV-"
        + clean(inv["source_inventory_segment_id"])
    )
    inv["source_system"] = "SAP_WM"
    inv["source_object"] = "LQUA"

    mcols = [c for c in [
        "material_id","material_type","material_group","base_uom",
        "is_batch_managed","is_shelf_life_relevant",
        "stock_placement_indicator","stock_removal_indicator",
        "storage_section_indicator",
    ] if c in material.columns]

    inv = inv.merge(material[mcols], on="material_id", how="left")

    if not batch.empty:
        bcols = [c for c in [
            "material_id","batch_id","expiration_date",
            "manufacture_date","last_goods_receipt_date",
        ] if c in batch.columns]

        inv = inv.merge(
            batch[bcols],
            on=["material_id","batch_id"],
            how="left",
        )

    inv.to_parquet(out / "inventory_segment.parquet", index=False)
    inv.to_csv(out / "inventory_segment.csv", index=False)

    # ------------------------------------------------------------------
    # 7) Material x Storage Type constraints
    # ------------------------------------------------------------------
    if not mlgt.empty:
        material_storage = mlgt.rename(columns={
            "MATNR":"material_id",
            "LGTYP":"storage_type",
            "LGPLA":"fixed_bin",
            "LPMAX":"maximum_bin_quantity",
            "LPMIN":"minimum_bin_quantity",
            "MAMNG":"control_quantity",
            "NSMNG":"replenishment_quantity",
            "KOBER":"picking_area",
            "RDMNG":"rounding_quantity",
            "LGPME":"storage_uom",
            "LPKAP":"replenishment_quantity_alt",
        }).copy()
    else:
        material_storage = pd.DataFrame(
            columns=["material_id","storage_type"]
        )

    material_storage.to_parquet(
        out / "material_storage_constraints.parquet",
        index=False,
    )
    material_storage.to_csv(
        out / "material_storage_constraints.csv",
        index=False,
    )

    # T301 remains the storage-type layer.
    storage_type = t301.rename(columns={
        "LGNUM":"warehouse_id",
        "LGTYP":"storage_type",
        "LTYPT":"storage_type_text",
    }).copy()

    storage_type.to_parquet(
        out / "storage_type_constraints.parquet",
        index=False,
    )
    storage_type.to_csv(
        out / "storage_type_constraints.csv",
        index=False,
    )

    # ------------------------------------------------------------------
    # 8) Slotting constraint base — facts only
    # ------------------------------------------------------------------
    slot = inv[[c for c in [
        "inventory_segment_id","material_id","batch_id",
        "warehouse_id","storage_type","storage_bin",
        "total_quantity","available_quantity",
        "goods_receipt_date","expiration_date",
        "material_type","is_batch_managed","is_shelf_life_relevant",
        "stock_placement_indicator","stock_removal_indicator",
    ] if c in inv.columns]].copy()

    mst_keys = set()
    if not material_storage.empty:
        mst_keys = set(
            clean(material_storage["material_id"])
            + "|"
            + clean(material_storage["storage_type"])
        )

    slot["has_material_storage_type_master"] = (
        clean(slot["material_id"])
        + "|"
        + clean(slot["storage_type"])
    ).isin(mst_keys)

    slot["constraint_status"] = "REQUIRES_RULE_EVALUATION"

    slot.to_parquet(out / "slotting_constraint_base.parquet", index=False)
    slot.to_csv(out / "slotting_constraint_base.csv", index=False)

    summary = {
        "warehouse": args.warehouse,
        "runtime_seconds": round(time.perf_counter() - started, 2),
        "inventory_segments": len(inv),
        "inventory_materials": int(inv["material_id"].nunique()),
        "material_profiles": len(material),
        "batch_profiles": len(batch),
        "material_storage_constraint_rows": len(material_storage),
        "storage_types": len(storage_type),
        "batch_managed_materials": int(material["is_batch_managed"].sum()),
        "shelf_life_relevant_materials": int(material["is_shelf_life_relevant"].sum()),
        "inventory_segments_with_expiry": int(
            (clean(inv["expiration_date"]) != "").sum()
        ) if "expiration_date" in inv.columns else 0,
        "lagp_strategy": {
            "action": "REUSE_EXISTING_PA2_BIN_MODEL",
            "step46_reloads_lagp": False,
            "existing_bin_model_reference": args.existing_bin_model,
        },
        "mchb_loaded": args.include_mchb,
        "principles": [
            "SAP Quant maps to canonical InventorySegment.",
            "LQUA is the current WM inventory source; MCHB is not required for Step 46.",
            "Batch master is reduced to material/batches present in current PA2 LQUA.",
            "Existing PA2 location/bin model is reused instead of rebuilding LAGP.",
            "Slotting recommendations remain blocked until hard constraints are evaluated."
        ],
        "outputs": {
            "inventory_segment": str(out / "inventory_segment.parquet"),
            "material_profile": str(out / "material_profile.parquet"),
            "batch_profile": str(out / "batch_profile.parquet"),
            "material_storage_constraints": str(out / "material_storage_constraints.parquet"),
            "storage_type_constraints": str(out / "storage_type_constraints.parquet"),
            "slotting_constraint_base": str(out / "slotting_constraint_base.parquet"),
        },
    }

    (out / "inventory_model_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\nSTEP 46 V2 COMPLETE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
