from __future__ import annotations

from pathlib import Path
from collections import defaultdict
import argparse
import json

import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()


def vals(df, col):
    if df.empty or col not in df.columns:
        return set()
    s = clean(df[col])
    return set(s[s != ""].unique())


def pct(a, b):
    return round(a * 100 / b, 2) if b else 0.0


def nsum(df, col):
    if df.empty or col not in df.columns:
        return None
    s = pd.to_numeric(
        clean(df[col]).str.replace(",", "", regex=False),
        errors="coerce",
    )
    return float(s.sum()) if s.notna().any() else None


def load_sources(staging_dir: Path):
    sources = {}

    for path in staging_dir.glob("*.parquet"):
        source = path.stem
        if source.startswith("_"):
            continue
        sources[source] = pd.read_parquet(path)

    return sources


def proc(df, flow):
    if df.empty:
        return {}

    return {
        "flow": flow,
        "rows": len(df),
        "deliveries": len(vals(df, "VBELN")),
        "items": len(df),
        "materials": len(vals(df, "MATNR")),
        "delivery_types": len(vals(df, "LFART")),
        "plants": len(vals(df, "WERKS")),
        "storage_locations": len(vals(df, "LGORT")),
        "reference_documents": len(
            vals(df, "VGBEL") | vals(df, "VGBEL_REF")
        ),
        "goods_movement_dates": len(vals(df, "WADAT_IST")),
        "delivery_qty_sum": nsum(df, "LFIMG"),
        "actual_qty_sum": nsum(df, "LGMNG"),
    }


def delivery_rows(df, flow):
    if df.empty or "VBELN" not in df.columns:
        return []

    rows = []

    for v, g in df.groupby("VBELN", dropna=False):
        if not str(v).strip():
            continue

        rows.append({
            "flow": flow,
            "delivery": v,
            "items": len(g),
            "materials": len(vals(g, "MATNR")),
            "delivery_types": ",".join(sorted(vals(g, "LFART"))),
            "plants": ",".join(sorted(vals(g, "WERKS"))),
            "storage_locations": ",".join(sorted(vals(g, "LGORT"))),
            "gm_dates": ",".join(sorted(vals(g, "WADAT_IST"))),
            "reference_documents": len(
                vals(g, "VGBEL") | vals(g, "VGBEL_REF")
            ),
            "delivery_qty_sum": nsum(g, "LFIMG"),
            "actual_qty_sum": nsum(g, "LGMNG"),
        })

    return rows


def add_relation(rows, label, child, parent):
    if not child:
        return
    matched = len(child & parent)
    rows.append({
        "relationship": label,
        "child_distinct": len(child),
        "matched": matched,
        "unmatched": len(child) - matched,
        "match_pct": pct(matched, len(child)),
    })


def field_completeness(sources):
    important = {
        "INBOUND_DELIVERY": [
            "VBELN","POSNR","LFART","WADAT_IST","MATNR","WERKS","LGORT",
            "LFIMG","LGMNG","MEINS","VGBEL","VGBEL_REF","VGPOS_REF","VGTYP"
        ],
        "OUTBOUND_DELIVERY": [
            "VBELN","POSNR","LFART","WADAT_IST","MATNR","WERKS","LGORT",
            "LFIMG","LGMNG","MEINS","VGBEL","VGBEL_REF","VGPOS_REF","VGTYP"
        ],
        "LTAP": [
            "TANUM","TAPOS","MATNR","BWLVS","VLTYP","VLPLA","NLTYP","NLPLA",
            "VSOLM","NISTA","PQUIT","QDATU","QZEIT","WDATU","WENUM","WEPOS"
        ],
        "LTAK": [
            "TANUM","BWLVS","BDATU","BZEIT","QDATU","QZEIT"
        ],
        "LQUA": [
            "LQNUM","MATNR","WERKS","CHARG","BESTQ","SOBKZ","SONUM",
            "LGTYP","LGPLA","VERME","GESME","MEINS","LENUM","WDATU"
        ],
        "MARA": [
            "MATNR","MTART","MATKL","MEINS","BRGEW","VOLUM","MHDHB","MHDRZ","XCHPF"
        ],
        "MARM": [
            "MATNR","MEINH","UMREZ","UMREN","LAENG","BREIT","HOEHE","VOLUM","BRGEW"
        ],
        "MLGN": [
            "MATNR","LGNUM","LGBKZ","LTKZE","LTKZA","LVSME"
        ],
        "MLGT": [
            "MATNR","LGNUM","LGTYP","LGPLA","LPMAX","LPMIN","MAMNG","NSMNG","RDMNG"
        ],
        "MCHA": [
            "MATNR","WERKS","CHARG","VFDAT","HSDAT"
        ],
        "MCH1": [
            "MATNR","CHARG","VFDAT","HSDAT"
        ],
        "LAGP": [
            "LGNUM","LGTYP","LGPLA","LGBER","LPTYP","MAXQU","SKZUE","SKZUA"
        ],
    }

    rows = []

    for source, fields in important.items():
        df = sources.get(source, pd.DataFrame())
        if df.empty:
            continue

        for field in fields:
            present = field in df.columns
            populated = (
                int((clean(df[field]) != "").sum())
                if present
                else 0
            )

            rows.append({
                "source": source,
                "field": field,
                "present": present,
                "populated_rows": populated,
                "total_rows": len(df),
                "population_pct": pct(populated, len(df)),
            })

    return pd.DataFrame(rows)


def main():
    p = argparse.ArgumentParser(
        description="Step 44B: Profile staged PA2 production Parquet sources."
    )
    p.add_argument(
        "--staging-dir",
        default=r"work\PA2\production\staging",
    )
    p.add_argument(
        "--output-dir",
        default=r"work\PA2\production\profile",
    )
    args = p.parse_args()

    staging_dir = Path(args.staging_dir)
    output_dir = Path(args.output_dir)

    if not staging_dir.exists():
        raise SystemExit(
            f"Staging folder not found: {staging_dir}. Run Step 44A first."
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading staged Parquet sources...", flush=True)
    sources = load_sources(staging_dir)

    if not sources:
        raise SystemExit("No staged Parquet sources found.")

    for source, df in sorted(sources.items()):
        print(f"  {source:20s} {len(df):>10,} rows")

    source_profile = []

    for source, df in sources.items():
        source_profile.append({
            "source": source,
            "rows": len(df),
            "columns": len(df.columns),
            "materials": len(vals(df, "MATNR")),
            "deliveries": len(vals(df, "VBELN")),
            "transfer_orders": len(vals(df, "TANUM")),
            "quants": len(vals(df, "LQNUM")),
            "batches": len(vals(df, "CHARG")),
            "bins": len(vals(df, "LGPLA")),
        })

    pd.DataFrame(source_profile).to_csv(
        output_dir / "source_profile.csv",
        index=False,
    )

    inbound = sources.get("INBOUND_DELIVERY", pd.DataFrame())
    outbound = sources.get("OUTBOUND_DELIVERY", pd.DataFrame())

    io_profile = pd.DataFrame([
        x
        for x in [
            proc(inbound, "INBOUND"),
            proc(outbound, "OUTBOUND"),
        ]
        if x
    ])

    io_profile.to_csv(
        output_dir / "inbound_outbound_profile.csv",
        index=False,
    )

    deliveries = pd.DataFrame(
        delivery_rows(inbound, "INBOUND")
        + delivery_rows(outbound, "OUTBOUND")
    )

    deliveries.to_csv(
        output_dir / "delivery_profile.csv",
        index=False,
    )

    workload = []

    for flow, df in [
        ("INBOUND", inbound),
        ("OUTBOUND", outbound),
    ]:
        if df.empty:
            continue

        delivery_count = len(vals(df, "VBELN"))

        workload.append({
            "flow": flow,
            "deliveries": delivery_count,
            "items": len(df),
            "materials": len(vals(df, "MATNR")),
            "avg_items_per_delivery": (
                round(len(df) / delivery_count, 2)
                if delivery_count
                else 0
            ),
            "delivery_qty_sum": nsum(df, "LFIMG"),
            "actual_qty_sum": nsum(df, "LGMNG"),
        })

    pd.DataFrame(workload).to_csv(
        output_dir / "process_workload_profile.csv",
        index=False,
    )

    mara = vals(sources.get("MARA", pd.DataFrame()), "MATNR")
    marm = vals(sources.get("MARM", pd.DataFrame()), "MATNR")
    mlgn = vals(sources.get("MLGN", pd.DataFrame()), "MATNR")
    mlgt = vals(sources.get("MLGT", pd.DataFrame()), "MATNR")
    lqua = vals(sources.get("LQUA", pd.DataFrame()), "MATNR")
    ltap = vals(sources.get("LTAP", pd.DataFrame()), "MATNR")
    inbound_mat = vals(inbound, "MATNR")
    outbound_mat = vals(outbound, "MATNR")

    universe = sorted(
        lqua | ltap | inbound_mat | outbound_mat
    )

    universe_rows = []

    for material in universe:
        universe_rows.append({
            "MATNR": material,
            "current_inventory": material in lqua,
            "execution": material in ltap,
            "inbound": material in inbound_mat,
            "outbound": material in outbound_mat,
            "has_MARA": material in mara,
            "has_MARM": material in marm,
            "has_MLGN": material in mlgn,
            "has_MLGT": material in mlgt,
        })

    pd.DataFrame(universe_rows).to_csv(
        output_dir / "material_universe_profile.csv",
        index=False,
    )

    relations = []

    add_relation(
        relations,
        "Inbound MATNR -> MARA",
        inbound_mat,
        mara,
    )
    add_relation(
        relations,
        "Outbound MATNR -> MARA",
        outbound_mat,
        mara,
    )
    add_relation(
        relations,
        "LQUA MATNR -> MARA",
        lqua,
        mara,
    )
    add_relation(
        relations,
        "LTAP MATNR -> MARA",
        ltap,
        mara,
    )
    add_relation(
        relations,
        "LQUA bin -> LAGP bin",
        vals(sources.get("LQUA", pd.DataFrame()), "LGPLA"),
        vals(sources.get("LAGP", pd.DataFrame()), "LGPLA"),
    )
    add_relation(
        relations,
        "LTAP TANUM -> LTAK TANUM",
        vals(sources.get("LTAP", pd.DataFrame()), "TANUM"),
        vals(sources.get("LTAK", pd.DataFrame()), "TANUM"),
    )

    pd.DataFrame(relations).to_csv(
        output_dir / "relationship_quality.csv",
        index=False,
    )

    comp = field_completeness(sources)
    comp.to_csv(
        output_dir / "field_completeness.csv",
        index=False,
    )

    # FIFO / FEFO readiness
    shelf_rows = []

    for source, field, meaning in [
        ("LQUA","WDATU","Stock age / GR date for FIFO analysis"),
        ("LQUA","CHARG","Batch identity on current quant"),
        ("MARA","XCHPF","Batch-managed material indicator"),
        ("MARA","MHDHB","Total shelf life"),
        ("MARA","MHDRZ","Minimum remaining shelf life"),
        ("MCHA","VFDAT","Shelf-life expiration date"),
        ("MCHA","HSDAT","Manufacture / production date"),
        ("MCH1","VFDAT","Shelf-life expiration date"),
        ("MCH1","HSDAT","Manufacture / production date"),
    ]:
        df = sources.get(source, pd.DataFrame())
        if df.empty:
            continue

        present = field in df.columns
        populated = int((clean(df[field]) != "").sum()) if present else 0

        shelf_rows.append({
            "source": source,
            "field": field,
            "meaning": meaning,
            "present": present,
            "populated_rows": populated,
            "total_rows": len(df),
            "population_pct": pct(populated, len(df)),
        })

    pd.DataFrame(shelf_rows).to_csv(
        output_dir / "batch_shelf_life_profile.csv",
        index=False,
    )

    summary = {
        "warehouse": "PA2",
        "period": "July 2026",
        "staging_dir": str(staging_dir),
        "sources_loaded": sorted(sources),
        "source_rows": {
            source: len(df)
            for source, df in sources.items()
        },
        "material_universe_count": len(universe),
        "inbound": proc(inbound, "INBOUND"),
        "outbound": proc(outbound, "OUTBOUND"),
        "relationship_checks": len(relations),
    }

    (
        output_dir
        / "production_profile_summary.json"
    ).write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\nPROFILE COMPLETE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
