from __future__ import annotations

from pathlib import Path
import argparse
import json
import re

import pandas as pd


GR_ALIASES = {
    "Mat. Doc.": "MBLNR",
    "MatYr": "MJAHR",
    "Pstng Date": "BUDAT",
    "Doc. Date": "BLDAT",
    "Entry Dte": "CPUDT",
    "Time": "CPUTM",
    "User name": "USNAM",
    "TCode": "TCODE",
    "Reference": "XBLNR",
    "Document Header Text": "BKTXT",
    "Doc. Type": "BLART",
    "Item": "ZEILE",
    "MvT": "BWART",
    "MTy": "BWART_TEXT_OR_ALT",
    "Material": "MATNR",
    "Plnt": "WERKS",
    "SLoc": "LGORT",
    "Batch": "CHARG",
    "S": "SHKZG",
    "Quantity": "MENGE",
    "BUn": "MEINS",
    "BUn.1": "MEINS_2",
    "PO": "EBELN",
    "Item.1": "EBELP",
    "Delivery": "VBELN_IM",
    "Vendor": "LIFNR",
    "Ref. Doc.": "REF_DOC",
    "Reference.1": "REFERENCE_2",
}


def clean_text(series: pd.Series) -> pd.Series:
    return (
        series
        .fillna("")
        .astype(str)
        .str.strip()
    )


def clean_id(series: pd.Series) -> pd.Series:
    # Preserve leading zeroes if they exist in source text.
    return clean_text(series).str.replace(r"\.0$", "", regex=True)


def clean_number(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        clean_text(series)
        .str.replace(",", "", regex=False)
        .str.replace(" ", "", regex=False),
        errors="coerce",
    )


def normalize_date(series: pd.Series) -> pd.Series:
    parsed = pd.to_datetime(series, errors="coerce")
    return parsed.dt.strftime("%Y-%m-%d").fillna("")


def normalize_time(series: pd.Series) -> pd.Series:
    return clean_text(series)


def read_gr(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".parquet":
        df = pd.read_parquet(path)
    elif path.suffix.lower() == ".csv":
        df = pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )
    else:
        df = pd.read_excel(
            path,
            dtype=str,
            engine="openpyxl",
        )

    # Rename duplicate Excel headers exactly as pandas exposes them.
    df = df.rename(columns=GR_ALIASES)

    # Validate the minimum transaction identity.
    required = ["MBLNR", "MJAHR", "ZEILE", "BWART", "MATNR", "MENGE"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(
            "GR extract is missing required columns: "
            + ", ".join(missing)
        )

    return df


def classify_movement(bwart: str) -> tuple[str, float, float]:
    """
    Returns:
      event_type,
      inventory_sign,
      physical_receipt_sign

    physical_receipt_sign avoids double counting 105 as a second physical receipt.
    """
    bwart = str(bwart).strip()

    mapping = {
        "101": ("GOODS_RECEIPT", 1.0, 1.0),
        "102": ("GOODS_RECEIPT_REVERSAL", -1.0, -1.0),
        "103": ("GR_BLOCKED_RECEIPT", 1.0, 1.0),
        "104": ("GR_BLOCKED_RECEIPT_REVERSAL", -1.0, -1.0),
        "105": ("GR_BLOCKED_RELEASE", 1.0, 0.0),
        "106": ("GR_BLOCKED_RELEASE_REVERSAL", -1.0, 0.0),
    }

    return mapping.get(
        bwart,
        ("OTHER_GOODS_MOVEMENT", 0.0, 0.0),
    )


def canonicalize_gr(df: pd.DataFrame, warehouse_id: str) -> tuple[pd.DataFrame, dict]:
    original_rows = len(df)

    work = df.copy()

    # SQVI can append total/footer lines. Real material-document items require these.
    for col in ["MBLNR", "MJAHR", "ZEILE", "BWART"]:
        work[col] = clean_id(work[col])

    real_mask = (
        (work["MBLNR"] != "")
        & (work["MJAHR"] != "")
        & (work["ZEILE"] != "")
        & (work["BWART"] != "")
    )

    footer_rows = int((~real_mask).sum())
    work = work.loc[real_mask].copy()

    id_cols = [
        "MBLNR", "MJAHR", "ZEILE", "MATNR", "WERKS", "LGORT",
        "CHARG", "EBELN", "EBELP", "VBELN_IM", "LIFNR",
        "XBLNR", "REF_DOC", "REFERENCE_2", "USNAM", "TCODE",
        "BLART", "SHKZG", "MEINS", "MEINS_2",
    ]

    for col in id_cols:
        if col in work.columns:
            work[col] = clean_id(work[col])

    for col in ["BUDAT", "BLDAT", "CPUDT"]:
        if col in work.columns:
            work[col] = normalize_date(work[col])

    if "CPUTM" in work.columns:
        work["CPUTM"] = normalize_time(work["CPUTM"])

    work["quantity"] = clean_number(work["MENGE"]).fillna(0.0)

    movement_meta = work["BWART"].apply(classify_movement)

    work["event_type"] = movement_meta.apply(lambda x: x[0])
    work["inventory_sign"] = movement_meta.apply(lambda x: x[1])
    work["physical_receipt_sign"] = movement_meta.apply(lambda x: x[2])

    work["signed_quantity"] = (
        work["quantity"]
        * work["inventory_sign"]
    )

    work["signed_physical_receipt_quantity"] = (
        work["quantity"]
        * work["physical_receipt_sign"]
    )

    work["warehouse_id"] = warehouse_id

    work["goods_movement_event_id"] = (
        warehouse_id
        + "-GR-"
        + work["MJAHR"]
        + "-"
        + work["MBLNR"]
        + "-"
        + work["ZEILE"]
    )

    work["material_document_id"] = (
        work["MJAHR"]
        + "-"
        + work["MBLNR"]
    )

    work["purchase_order_item_id"] = ""
    po_mask = (
        work.get("EBELN", "").astype(str).str.strip() != ""
    )
    if "EBELP" in work.columns:
        work.loc[po_mask, "purchase_order_item_id"] = (
            work.loc[po_mask, "EBELN"]
            + "-"
            + work.loc[po_mask, "EBELP"]
        )

    work["batch_key"] = ""
    if "CHARG" in work.columns:
        batch_mask = (
            (work["MATNR"] != "")
            & (work["CHARG"] != "")
        )
        work.loc[batch_mask, "batch_key"] = (
            work.loc[batch_mask, "MATNR"]
            + "|"
            + work.loc[batch_mask, "CHARG"]
        )

    work["posting_timestamp"] = work.get("BUDAT", "")
    if "CPUDT" in work.columns and "CPUTM" in work.columns:
        cpudt = clean_text(work["CPUDT"])
        cputm = clean_text(work["CPUTM"])
        work["system_entry_timestamp"] = (
            cpudt
            + cputm.where(cputm == "", "T" + cputm)
        )
    else:
        work["system_entry_timestamp"] = ""

    # Detect duplicate material document items after removing footer rows.
    duplicate_key = work.duplicated(
        subset=["MBLNR", "MJAHR", "ZEILE"],
        keep=False,
    )

    work["duplicate_material_document_item"] = duplicate_key

    summary = {
        "warehouse": warehouse_id,
        "raw_rows": original_rows,
        "footer_or_total_rows_removed": footer_rows,
        "canonical_event_rows": len(work),
        "material_documents": int(work["material_document_id"].nunique()),
        "materials": int(work["MATNR"].nunique()),
        "batches": int(
            work.loc[work.get("CHARG", "") != "", "CHARG"].nunique()
        ) if "CHARG" in work.columns else 0,
        "purchase_orders": int(
            work.loc[work.get("EBELN", "") != "", "EBELN"].nunique()
        ) if "EBELN" in work.columns else 0,
        "vendors": int(
            work.loc[work.get("LIFNR", "") != "", "LIFNR"].nunique()
        ) if "LIFNR" in work.columns else 0,
        "deliveries_populated_rows": int(
            (work.get("VBELN_IM", "").astype(str).str.strip() != "").sum()
        ) if "VBELN_IM" in work.columns else 0,
        "duplicate_document_item_rows": int(duplicate_key.sum()),
        "movement_types": {
            str(k): int(v)
            for k, v in work["BWART"].value_counts().sort_index().items()
        },
        "event_types": {
            str(k): int(v)
            for k, v in work["event_type"].value_counts().items()
        },
        "net_inventory_quantity": float(work["signed_quantity"].sum()),
        "net_physical_receipt_quantity": float(
            work["signed_physical_receipt_quantity"].sum()
        ),
    }

    preferred = [
        "goods_movement_event_id",
        "warehouse_id",
        "event_type",
        "MBLNR",
        "MJAHR",
        "ZEILE",
        "material_document_id",
        "BWART",
        "BUDAT",
        "BLDAT",
        "CPUDT",
        "CPUTM",
        "posting_timestamp",
        "system_entry_timestamp",
        "MATNR",
        "WERKS",
        "LGORT",
        "CHARG",
        "batch_key",
        "quantity",
        "signed_quantity",
        "signed_physical_receipt_quantity",
        "MEINS",
        "SHKZG",
        "EBELN",
        "EBELP",
        "purchase_order_item_id",
        "VBELN_IM",
        "LIFNR",
        "USNAM",
        "TCODE",
        "XBLNR",
        "REF_DOC",
        "REFERENCE_2",
        "BKTXT",
        "duplicate_material_document_item",
    ]

    existing = [c for c in preferred if c in work.columns]
    remaining = [c for c in work.columns if c not in existing]

    return work[existing + remaining], summary


def load_optional_parquet(path: str | None) -> pd.DataFrame:
    if not path:
        return pd.DataFrame()

    p = Path(path)

    if not p.exists():
        return pd.DataFrame()

    return pd.read_parquet(p)


def relationship_analysis(
    gr: pd.DataFrame,
    inbound: pd.DataFrame,
    ltap: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    detail = gr[
        [
            c for c in [
                "goods_movement_event_id",
                "MBLNR", "MJAHR", "ZEILE",
                "MATNR", "CHARG", "WERKS", "LGORT",
                "EBELN", "EBELP", "VBELN_IM",
                "BWART", "BUDAT", "quantity",
            ]
            if c in gr.columns
        ]
    ].copy()

    detail["inbound_delivery_direct_match"] = False
    detail["ltap_gr_document_match"] = False

    # 1) Strongest inbound link: GR delivery field -> inbound delivery VBELN.
    if (
        not inbound.empty
        and "VBELN" in inbound.columns
        and "VBELN_IM" in gr.columns
    ):
        inbound_delivery_set = set(
            clean_id(inbound["VBELN"])
        )
        inbound_delivery_set.discard("")

        gr_delivery = clean_id(gr["VBELN_IM"])

        matched = gr_delivery.isin(inbound_delivery_set) & (gr_delivery != "")

        detail["inbound_delivery_direct_match"] = matched.values

        populated = int((gr_delivery != "").sum())
        rows.append({
            "relationship": "GR Delivery -> Inbound Delivery VBELN",
            "method": "DIRECT_DOCUMENT_KEY",
            "gr_rows_eligible": populated,
            "gr_rows_matched": int(matched.sum()),
            "match_pct": round(
                int(matched.sum()) / populated * 100,
                2,
            ) if populated else 0.0,
        })

    # 2) Strong LTAP link where LTAP has GR document/item references.
    if (
        not ltap.empty
        and "WENUM" in ltap.columns
        and "MBLNR" in gr.columns
    ):
        ltap_doc = clean_id(ltap["WENUM"])

        if "WEPOS" in ltap.columns:
            ltap_item = clean_id(ltap["WEPOS"])
        else:
            ltap_item = pd.Series(
                [""] * len(ltap),
                index=ltap.index,
            )

        exact_keys = set(
            (
                ltap_doc
                + "|"
                + ltap_item
            ).loc[
                (ltap_doc != "")
                & (ltap_item != "")
            ]
        )

        doc_keys = set(
            ltap_doc.loc[
                ltap_doc != ""
            ]
        )

        gr_doc = clean_id(gr["MBLNR"])
        gr_item = clean_id(gr["ZEILE"])

        gr_exact = (
            gr_doc + "|" + gr_item
        )

        exact_match = gr_exact.isin(exact_keys)
        doc_match = gr_doc.isin(doc_keys)

        best_match = exact_match | doc_match

        detail["ltap_gr_document_match"] = best_match.values

        rows.append({
            "relationship": "GR Material Document -> LTAP WENUM/WEPOS",
            "method": "EXACT_ITEM_THEN_DOCUMENT",
            "gr_rows_eligible": len(gr),
            "gr_rows_matched": int(best_match.sum()),
            "match_pct": round(
                int(best_match.sum()) / len(gr) * 100,
                2,
            ) if len(gr) else 0.0,
        })

    return pd.DataFrame(rows), detail


def build_profiles(gr: pd.DataFrame, output_dir: Path):
    # Movement type profile
    mt = (
        gr.groupby(
            ["BWART", "event_type"],
            dropna=False,
        )
        .agg(
            rows=("goods_movement_event_id", "count"),
            documents=("material_document_id", "nunique"),
            materials=("MATNR", "nunique"),
            quantity=("quantity", "sum"),
            signed_quantity=("signed_quantity", "sum"),
            physical_receipt_quantity=(
                "signed_physical_receipt_quantity",
                "sum",
            ),
        )
        .reset_index()
    )

    mt.to_csv(
        output_dir / "gr_movement_type_profile.csv",
        index=False,
    )

    # Daily profile
    if "BUDAT" in gr.columns:
        daily = (
            gr.groupby(
                ["BUDAT", "event_type"],
                dropna=False,
            )
            .agg(
                rows=("goods_movement_event_id", "count"),
                documents=("material_document_id", "nunique"),
                materials=("MATNR", "nunique"),
                signed_quantity=("signed_quantity", "sum"),
                physical_receipt_quantity=(
                    "signed_physical_receipt_quantity",
                    "sum",
                ),
            )
            .reset_index()
        )

        daily.to_csv(
            output_dir / "gr_daily_profile.csv",
            index=False,
        )

    # Plant/storage location
    plant_sloc = (
        gr.groupby(
            ["WERKS", "LGORT"],
            dropna=False,
        )
        .agg(
            rows=("goods_movement_event_id", "count"),
            documents=("material_document_id", "nunique"),
            materials=("MATNR", "nunique"),
            signed_quantity=("signed_quantity", "sum"),
        )
        .reset_index()
        .sort_values("rows", ascending=False)
    )

    plant_sloc.to_csv(
        output_dir / "gr_plant_sloc_profile.csv",
        index=False,
    )

    # Posting mechanism
    if "TCODE" in gr.columns:
        tcode = (
            gr.groupby(
                ["TCODE"],
                dropna=False,
            )
            .agg(
                rows=("goods_movement_event_id", "count"),
                documents=("material_document_id", "nunique"),
                materials=("MATNR", "nunique"),
            )
            .reset_index()
            .sort_values("rows", ascending=False)
        )

        tcode.to_csv(
            output_dir / "gr_tcode_profile.csv",
            index=False,
        )


def main():
    p = argparse.ArgumentParser(
        description=(
            "Step 45A: Canonicalize PA2 Goods Receipt extract "
            "and analyze relationships to inbound deliveries and LTAP."
        )
    )

    p.add_argument(
        "--gr",
        required=True,
        help="PA2 GR Excel/CSV/Parquet extract.",
    )

    p.add_argument(
        "--warehouse",
        default="PA2",
    )

    p.add_argument(
        "--inbound-parquet",
        default=r"work\PA2\production\staging\INBOUND_DELIVERY.parquet",
    )

    p.add_argument(
        "--ltap-parquet",
        default=r"work\PA2\production\staging\LTAP.parquet",
    )

    p.add_argument(
        "--output-dir",
        default=r"work\PA2\production\canonical\gr",
    )

    args = p.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Reading GR extract...", flush=True)

    raw = read_gr(
        Path(args.gr)
    )

    canonical, summary = canonicalize_gr(
        raw,
        args.warehouse,
    )

    print(
        f"Canonical GR events: {len(canonical):,}",
        flush=True,
    )

    canonical.to_parquet(
        output_dir / "goods_movement_events.parquet",
        index=False,
    )

    canonical.to_csv(
        output_dir / "goods_movement_events.csv",
        index=False,
    )

    build_profiles(
        canonical,
        output_dir,
    )

    inbound = load_optional_parquet(
        args.inbound_parquet
    )

    ltap = load_optional_parquet(
        args.ltap_parquet
    )

    relationship_summary, relationship_detail = relationship_analysis(
        canonical,
        inbound,
        ltap,
    )

    relationship_summary.to_csv(
        output_dir / "gr_relationship_quality.csv",
        index=False,
    )

    relationship_detail.to_csv(
        output_dir / "gr_relationship_detail.csv",
        index=False,
    )

    if not relationship_summary.empty:
        summary["relationships"] = (
            relationship_summary.to_dict(
                orient="records"
            )
        )
    else:
        summary["relationships"] = []

    summary["outputs"] = {
        "canonical_events": str(
            output_dir / "goods_movement_events.parquet"
        ),
        "movement_profile": str(
            output_dir / "gr_movement_type_profile.csv"
        ),
        "daily_profile": str(
            output_dir / "gr_daily_profile.csv"
        ),
        "plant_sloc_profile": str(
            output_dir / "gr_plant_sloc_profile.csv"
        ),
        "relationship_quality": str(
            output_dir / "gr_relationship_quality.csv"
        ),
        "relationship_detail": str(
            output_dir / "gr_relationship_detail.csv"
        ),
    }

    (
        output_dir
        / "gr_canonical_summary.json"
    ).write_text(
        json.dumps(
            summary,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nSTEP 45A COMPLETE")
    print(
        json.dumps(
            summary,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
