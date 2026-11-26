from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.spatial.bin_parser_v2 import parse_warehouse_bin


def first_col(frame, candidates):
    return next((c for c in candidates if c in frame.columns), None)


def main():
    p = argparse.ArgumentParser(
        description="Stage 33: Build current SAP WM inventory twin from LQUA."
    )
    p.add_argument("--lqua", required=True)
    p.add_argument("--ltap")
    p.add_argument("--output-dir", required=True)
    a = p.parse_args()

    lqua = pd.read_csv(
        a.lqua,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    type_col = first_col(lqua, ["LGTYP", "storage_type"])
    bin_col = first_col(lqua, ["LGPLA", "storage_bin"])
    material_col = first_col(lqua, ["MATNR", "material"])
    quant_col = first_col(lqua, ["LQNUM", "quant"])
    qty_col = first_col(lqua, ["VERME", "GESME", "quantity"])
    uom_col = first_col(lqua, ["MEINS", "uom"])
    su_col = first_col(lqua, ["LENUM", "storage_unit", "storage_unit_number"])
    stock_col = first_col(lqua, ["BESTQ", "stock_category"])

    if not bin_col or not material_col:
        raise KeyError(
            "LQUA must contain storage bin (LGPLA) and material (MATNR)."
        )

    rows = []

    for _, source in lqua.iterrows():
        storage_bin = str(source[bin_col]).strip().upper()
        parsed = parse_warehouse_bin(storage_bin)

        rows.append({
            "storage_type": str(source[type_col]).strip() if type_col else "",
            "storage_bin": storage_bin,
            "material": str(source[material_col]).strip(),
            "quant": str(source[quant_col]).strip() if quant_col else "",
            "quantity": float(pd.to_numeric(source[qty_col], errors="coerce")) if qty_col and pd.notna(pd.to_numeric(source[qty_col], errors="coerce")) else 0.0,
            "uom": str(source[uom_col]).strip() if uom_col else "",
            "storage_unit": str(source[su_col]).strip() if su_col else "",
            "stock_category": str(source[stock_col]).strip() if stock_col else "",
            "zone": parsed.zone if parsed else "",
            "aisle": parsed.aisle if parsed else None,
            "aisle_pair": parsed.aisle_pair if parsed else None,
            "side": parsed.side if parsed else "",
            "column": parsed.column if parsed else None,
            "row": parsed.row if parsed else None,
            "bin_parse_status": "PARSED" if parsed else "UNPARSED",
        })

    state = pd.DataFrame(rows)

    if a.ltap and Path(a.ltap).exists():
        ltap = pd.read_csv(
            a.ltap,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )
        mat_col = first_col(ltap, ["MATNR", "material"])
        source_bin_col = first_col(
            ltap,
            ["VLPLA", "source_bin", "storage_bin"],
        )

        if mat_col and source_bin_col:
            velocity = (
                ltap.groupby(
                    [mat_col, source_bin_col],
                    as_index=False,
                )
                .size()
                .rename(columns={
                    mat_col: "material",
                    source_bin_col: "storage_bin",
                    "size": "historical_picks",
                })
            )
            velocity["material"] = velocity["material"].astype(str).str.strip()
            velocity["storage_bin"] = (
                velocity["storage_bin"]
                .astype(str)
                .str.strip()
                .str.upper()
            )

            state = state.merge(
                velocity,
                on=["material", "storage_bin"],
                how="left",
            )

    if "historical_picks" not in state.columns:
        state["historical_picks"] = 0

    state["historical_picks"] = pd.to_numeric(
        state["historical_picks"],
        errors="coerce",
    ).fillna(0).astype(int)

    out = Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    state_path = out / "inventory_state.csv"
    material_path = out / "inventory_by_material.csv"
    bin_path = out / "inventory_by_bin.csv"
    summary_path = out / "inventory_summary.json"

    state.to_csv(state_path, index=False)

    by_material = (
        state.groupby("material", as_index=False)
        .agg(
            quantity=("quantity", "sum"),
            occupied_bins=("storage_bin", "nunique"),
            quants=("quant", "count"),
            historical_picks=("historical_picks", "sum"),
        )
        .sort_values("historical_picks", ascending=False)
    )
    by_material.to_csv(material_path, index=False)

    by_bin = (
        state.groupby(
            ["storage_type", "storage_bin", "zone"],
            as_index=False,
        )
        .agg(
            materials=("material", "nunique"),
            quants=("quant", "count"),
            quantity=("quantity", "sum"),
            historical_picks=("historical_picks", "sum"),
        )
        .sort_values("historical_picks", ascending=False)
    )
    by_bin.to_csv(bin_path, index=False)

    summary = {
        "quants": len(state),
        "materials": int(state["material"].nunique()),
        "occupied_bins": int(state["storage_bin"].nunique()),
        "storage_units": int(
            state.loc[
                state["storage_unit"].astype(str).str.strip() != "",
                "storage_unit",
            ].nunique()
        ),
        "structured_bins": int(
            state.loc[
                state["bin_parse_status"] == "PARSED",
                "storage_bin",
            ].nunique()
        ),
        "active_pick_bins": int(
            state.loc[
                state["historical_picks"] > 0,
                "storage_bin",
            ].nunique()
        ),
        "outputs": {
            "inventory_state": str(state_path),
            "inventory_by_material": str(material_path),
            "inventory_by_bin": str(bin_path),
        },
    }

    summary_path.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
