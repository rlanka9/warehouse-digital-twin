from __future__ import annotations

from pathlib import Path
from collections import defaultdict
import argparse
import json
import re
import sys

import pandas as pd


# ---------------------------------------------------------------------------
# SAP source recognition
# ---------------------------------------------------------------------------

SOURCE_PATTERNS = {
    "LAGP": [r"^LAGP(?:_|\.|$)"],
    "LQUA": [r"^LQUA(?:_|\.|$)"],
    "LTAK": [r"^LTAK(?:_|\.|$)"],
    "LTAP": [r"^LTAP(?:_|\.|$)"],
    "MARA": [r"^MARA(?:_|\.|$)"],
    "MARM": [r"^MARM(?:_|\.|$)"],
    "MLGN": [r"^MLGN(?:_|\.|$)"],
    "MLGT": [r"^MLGT(?:_|\.|$)"],
    "T300": [r"^T300(?:_|\.|$)"],
    "T301": [r"^T301(?:_|\.|$)"],
    "MCHA": [r"^MCHA(?:_|\.|$)"],
    "MCH1": [r"^MCH1(?:_|\.|$)"],
    "MCHB": [r"^MCHB(?:_|\.|$)"],
    "LEIN": [r"^LEIN(?:_|\.|$)"],
    "LIKP_LIPS": [
        r"^LIKP[_\- ]?LIPS(?:_|\.|$)",
        r"^LIPS[_\- ]?LIKP(?:_|\.|$)",
    ],
    "LIKP": [r"^LIKP(?:_|\.|$)"],
    "LIPS": [r"^LIPS(?:_|\.|$)"],
}

SUPPORTED_SUFFIXES = {".xlsx", ".xls", ".csv"}

# Raw extraction aliases. We keep originals untouched, but normalize in memory
# to make profiling work with SE16/SE16H combined views and technical extracts.
ALIASES = {
    # Core identifiers
    "Warehouse No.": "LGNUM",
    "Warehouse No": "LGNUM",
    "Warehouse Number": "LGNUM",
    "Storage Type": "LGTYP",
    "Storage Bin": "LGPLA",
    "Material": "MATNR",
    "Plant": "WERKS",
    "Batch": "CHARG",
    "Quant": "LQNUM",
    "Stock Category": "BESTQ",
    "Special Stock": "SOBKZ",
    "Spec.Stock No.": "SONUM",
    "Spec.Stock No": "SONUM",

    # LTAP / WM execution
    "Transfer Order": "TANUM",
    "Transfer order": "TANUM",
    "Transfer order item": "TAPOS",
    "Confirmation": "PQUIT",
    "Confirmation date": "QDATU",
    "Confirmation time": "QZEIT",
    "User": "QNAME",
    "Source Storage Type": "VLTYP",
    "Source Storage Bin": "VLPLA",
    "Destination Storage Type": "NLTYP",
    "Destination Storage Bin": "NLPLA",
    "GR Date": "WDATU",
    "GR Number": "WENUM",
    "Goods receipt item": "WEPOS",
    "Weight": "BRGEW",
    "Weight unit": "GEWEI",

    # Combined LIKP/LIPS view observed in PA2 extract
    "Delivery": "VBELN",
    "Item": "POSNR",
    "Delivery Type": "LFART",
    "Sales Organization": "VKORG",
    "Distribution Channel": "VTWEG",
    "Act. Gds Mvmnt Date": "WADAT_IST",
    "Shipping Point/Receiving Pt": "VSTEL",
    "Ship-to party": "KUNNR_SHIPTO",
    "Sold-to party": "KUNNR_SOLDTO",
    "Item category": "PSTYV",
    "Delivery quantity": "LFIMG",
    "Base Unit of Measure": "MEINS",
    "Sales unit": "VRKME",
    "Actual delivery qty": "LGMNG",
    "Originating document": "VGBEL",
    "Reference document": "VGBEL_REF",
    "Reference item": "VGPOS_REF",
    "SD document categ.": "VGTYP",

    # MLGT
    "Maximum bin qty": "LPMAX",
    "Minimum bin qty": "LPMIN",
    "Control qty": "MAMNG",
    "Replenish.qty": "NSMNG",
    "Replenish.qty.": "NSMNG",
    "Picking Area": "KOBER",
    "Rounding qty": "RDMNG",

    # Generic display text
    "Stor. bin type": "LPTYP",
    "Storage Section": "LGBER",
}


# ---------------------------------------------------------------------------
# Profiling field groups
# ---------------------------------------------------------------------------

FIELD_GROUPS = {
    "LQUA": [
        "LGNUM", "LQNUM", "MATNR", "WERKS", "CHARG",
        "BESTQ", "SOBKZ", "SONUM", "LGTYP", "LGPLA",
        "PLPOS", "SKZUE", "SKZUA", "VERME", "GESME",
        "MEINS", "LENUM", "WDATU",
    ],
    "LTAP": [
        "LGNUM", "TANUM", "TAPOS", "MATNR", "BWLVS",
        "VLTYP", "VLPLA", "NLTYP", "NLPLA",
        "VSOLM", "NISTA", "MEINS", "PQUIT",
        "QDATU", "QZEIT", "QNAME", "WDATU",
        "BRGEW", "GEWEI", "WENUM", "WEPOS",
    ],
    "LTAK": [
        "LGNUM", "TANUM", "BWLVS", "BDATU", "BZEIT",
        "QDATU", "QZEIT", "BNAME", "QNAME",
    ],
    "LAGP": [
        "LGNUM", "LGTYP", "LGPLA", "LGBER", "LPTYP",
        "SKZUA", "SKZUE", "SKZSA", "SKZSE", "ANZQU",
        "MAXQU", "ANZLE",
    ],
    "MARA": [
        "MATNR", "MTART", "MATKL", "MEINS",
        "BRGEW", "NTGEW", "GEWEI", "VOLUM",
        "VOLEH", "MHDHB", "MHDRZ", "XCHPF",
    ],
    "MARM": [
        "MATNR", "MEINH", "UMREZ", "UMREN",
        "EAN11", "LAENG", "BREIT", "HOEHE",
        "MEABM", "VOLUM", "VOLEH", "BRGEW", "GEWEI",
    ],
    "MLGN": [
        "MATNR", "LGNUM", "LGBKZ", "LTKZE", "LTKZA",
        "LHMG1", "LHMG2", "LHMG3",
        "LHME1", "LHME2", "LHME3",
        "LETY1", "LETY2", "LETY3",
        "LVSME", "KZZUL", "BLOCK",
    ],
    "MLGT": [
        "MATNR", "LGNUM", "LGTYP", "LVORM",
        "LGPLA", "LPMAX", "LPMIN", "MAMNG",
        "NSMNG", "KOBER", "RDMNG",
    ],
    "MCHA": [
        "MATNR", "WERKS", "CHARG", "LVORM",
        "ERSDA", "LAEDA", "VFDAT", "HSDAT",
    ],
    "MCH1": [
        "MATNR", "CHARG", "LVORM",
        "ERSDA", "LAEDA", "VFDAT", "HSDAT",
    ],
    "MCHB": [
        "MATNR", "WERKS", "LGORT", "CHARG",
        "CLABS", "CINSM", "CSPEM", "CEINM",
    ],
    "LEIN": [
        "LGNUM", "LENUM", "LETYP", "LGTYP", "LGPLA",
        "MATNR", "WERKS", "CHARG",
    ],
    "LIKP_LIPS": [
        "VBELN", "POSNR", "LFART", "WADAT_IST",
        "VSTEL", "MATNR", "WERKS", "LGORT",
        "LFIMG", "LGMNG", "MEINS",
        "VGBEL", "VGBEL_REF", "VGPOS_REF", "VGTYP",
    ],
    "T300": ["LGNUM"],
    "T301": ["LGNUM", "LGTYP"],
}


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def pct(a, b):
    return round((a / b * 100.0), 2) if b else 0.0


def clean_series(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip()


def value_set(df: pd.DataFrame, column: str) -> set[str]:
    if column not in df.columns:
        return set()
    s = clean_series(df[column])
    return set(s[s != ""].unique())


def populated_count(df: pd.DataFrame, column: str) -> int:
    if column not in df.columns:
        return 0
    return int((clean_series(df[column]) != "").sum())


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    raw = [str(c).strip() for c in df.columns]

    renamed = {}
    occurrence = defaultdict(int)

    for col in raw:
        # Excel often appends .1 on duplicate description columns.
        base = re.sub(r"\.\d+$", "", col).strip()
        technical = ALIASES.get(col, ALIASES.get(base, col))

        occurrence[technical] += 1
        if occurrence[technical] == 1:
            renamed[col] = technical
        else:
            # Preserve duplicate field rather than overwrite it.
            renamed[col] = f"{technical}__{occurrence[technical]}"

    df.columns = [renamed.get(c, c) for c in raw]
    return df


def detect_source(path: Path) -> str | None:
    upper = path.name.upper()

    # Combined view first.
    for source in ["LIKP_LIPS"]:
        for pattern in SOURCE_PATTERNS[source]:
            if re.match(pattern, upper, flags=re.I):
                return source

    for source, patterns in SOURCE_PATTERNS.items():
        if source == "LIKP_LIPS":
            continue
        if any(re.match(pattern, upper, flags=re.I) for pattern in patterns):
            return source

    return None


def discover_files(root: Path) -> list[dict]:
    records = []

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue

        source = detect_source(path)
        if not source:
            continue

        records.append({
            "source": source,
            "path": path,
            "file": path.name,
            "relative_path": str(path.relative_to(root)),
            "size_bytes": path.stat().st_size,
            "is_staging": "_staging" in path.stem.lower(),
        })

    return records


def select_files(records: list[dict]) -> list[dict]:
    """
    Avoid double counting staging CSVs when final Excel exports exist.
    Retain every part file (part1/part2, LTAP_1/LTAP_2).
    """
    by_source = defaultdict(list)

    for rec in records:
        by_source[rec["source"]].append(rec)

    selected = []

    for source, group in by_source.items():
        final = [r for r in group if not r["is_staging"]]
        selected.extend(final if final else group)

    return sorted(
        selected,
        key=lambda r: (r["source"], r["relative_path"].lower()),
    )


def read_excel_all_sheets(path: Path) -> list[pd.DataFrame]:
    book = pd.ExcelFile(path)
    frames = []

    for sheet in book.sheet_names:
        frame = pd.read_excel(
            path,
            sheet_name=sheet,
            dtype=str,
        ).fillna("")

        if frame.empty:
            continue

        frame["_source_sheet"] = sheet
        frames.append(frame)

    return frames


def read_source_file(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()

    if suffix == ".csv":
        df = pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )
        df["_source_sheet"] = ""
        return normalize_columns(df)

    frames = read_excel_all_sheets(path)
    if not frames:
        return pd.DataFrame()

    frames = [normalize_columns(f) for f in frames]

    # Different sheets may have slightly different layouts; concat safely.
    return pd.concat(
        frames,
        ignore_index=True,
        sort=False,
    )


def load_sources(selected: list[dict]) -> tuple[dict[str, pd.DataFrame], list[dict]]:
    grouped = defaultdict(list)
    read_log = []

    for rec in selected:
        path = rec["path"]
        try:
            frame = read_source_file(path)
            if frame.empty:
                read_log.append({
                    "source": rec["source"],
                    "file": rec["relative_path"],
                    "status": "EMPTY",
                    "rows": 0,
                    "columns": 0,
                    "error": "",
                })
                continue

            frame["_source_file"] = rec["relative_path"]
            grouped[rec["source"]].append(frame)

            read_log.append({
                "source": rec["source"],
                "file": rec["relative_path"],
                "status": "OK",
                "rows": len(frame),
                "columns": len(frame.columns),
                "error": "",
            })
        except Exception as exc:
            read_log.append({
                "source": rec["source"],
                "file": rec["relative_path"],
                "status": "ERROR",
                "rows": 0,
                "columns": 0,
                "error": str(exc),
            })

    sources = {}

    for source, frames in grouped.items():
        sources[source] = pd.concat(
            frames,
            ignore_index=True,
            sort=False,
        )

    return sources, read_log


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------

def source_profile(source: str, df: pd.DataFrame) -> dict:
    row = {
        "source": source,
        "rows": len(df),
        "columns": len(df.columns),
        "materials": len(value_set(df, "MATNR")),
    }

    if source == "LQUA":
        row.update({
            "quants": len(value_set(df, "LQNUM")),
            "occupied_bins": len(value_set(df, "LGPLA")),
            "storage_types": len(value_set(df, "LGTYP")),
            "batches": len(value_set(df, "CHARG")),
            "storage_units": len(value_set(df, "LENUM")),
        })

    elif source == "LTAP":
        row.update({
            "transfer_orders": len(value_set(df, "TANUM")),
            "source_bins": len(value_set(df, "VLPLA")),
            "destination_bins": len(value_set(df, "NLPLA")),
            "movement_types": len(value_set(df, "BWLVS")),
            "confirmation_dates": len(value_set(df, "QDATU")),
        })

    elif source == "LTAK":
        row.update({
            "transfer_orders": len(value_set(df, "TANUM")),
            "movement_types": len(value_set(df, "BWLVS")),
        })

    elif source == "LAGP":
        row.update({
            "bins": len(value_set(df, "LGPLA")),
            "storage_types": len(value_set(df, "LGTYP")),
        })

    elif source == "MARM":
        row.update({
            "uoms": len(value_set(df, "MEINH")),
        })

    elif source == "MLGT":
        row.update({
            "storage_types": len(value_set(df, "LGTYP")),
            "fixed_bins": len(value_set(df, "LGPLA")),
        })

    elif source in {"MCHA", "MCH1", "MCHB"}:
        row.update({
            "batches": len(value_set(df, "CHARG")),
        })

    elif source == "LEIN":
        row.update({
            "storage_units": len(value_set(df, "LENUM")),
        })

    elif source == "LIKP_LIPS":
        row.update({
            "deliveries": len(value_set(df, "VBELN")),
            "delivery_types": len(value_set(df, "LFART")),
            "plants": len(value_set(df, "WERKS")),
            "reference_documents": len(
                value_set(df, "VGBEL") |
                value_set(df, "VGBEL_REF")
            ),
        })

    return row


def build_completeness(sources):
    rows = []

    for source, df in sources.items():
        fields = FIELD_GROUPS.get(source, [])

        for field in fields:
            present = field in df.columns
            populated = populated_count(df, field) if present else 0

            rows.append({
                "source": source,
                "field": field,
                "present": present,
                "populated_rows": populated,
                "total_rows": len(df),
                "population_pct": pct(populated, len(df)),
            })

    return pd.DataFrame(rows)


def relationship_quality(sources):
    rows = []

    def add(
        relationship: str,
        child_source: str,
        child_values: set[str],
        parent_source: str,
        parent_values: set[str],
    ):
        if not child_values:
            return

        matched = len(child_values & parent_values)

        rows.append({
            "relationship": relationship,
            "child_source": child_source,
            "parent_source": parent_source,
            "child_distinct": len(child_values),
            "matched": matched,
            "unmatched": len(child_values) - matched,
            "match_pct": pct(matched, len(child_values)),
        })

    mara = value_set(sources.get("MARA", pd.DataFrame()), "MATNR")
    marm = value_set(sources.get("MARM", pd.DataFrame()), "MATNR")
    mlgn = value_set(sources.get("MLGN", pd.DataFrame()), "MATNR")
    mlgt = value_set(sources.get("MLGT", pd.DataFrame()), "MATNR")
    lqua_mat = value_set(sources.get("LQUA", pd.DataFrame()), "MATNR")
    ltap_mat = value_set(sources.get("LTAP", pd.DataFrame()), "MATNR")
    delivery_mat = value_set(
        sources.get("LIKP_LIPS", pd.DataFrame()),
        "MATNR",
    )

    add("LQUA.MATNR -> MARA.MATNR", "LQUA", lqua_mat, "MARA", mara)
    add("LTAP.MATNR -> MARA.MATNR", "LTAP", ltap_mat, "MARA", mara)
    add("Delivery MATNR -> MARA.MATNR", "LIKP_LIPS", delivery_mat, "MARA", mara)

    add(
        "Current inventory materials -> MARM",
        "LQUA",
        lqua_mat,
        "MARM",
        marm,
    )

    add(
        "Current inventory materials -> MLGN",
        "LQUA",
        lqua_mat,
        "MLGN",
        mlgn,
    )

    add(
        "Current inventory materials -> MLGT",
        "LQUA",
        lqua_mat,
        "MLGT",
        mlgt,
    )

    lqua_bins = value_set(
        sources.get("LQUA", pd.DataFrame()),
        "LGPLA",
    )

    lagp_bins = value_set(
        sources.get("LAGP", pd.DataFrame()),
        "LGPLA",
    )

    add(
        "LQUA.LGPLA -> LAGP.LGPLA",
        "LQUA",
        lqua_bins,
        "LAGP",
        lagp_bins,
    )

    ltap_to = value_set(
        sources.get("LTAP", pd.DataFrame()),
        "TANUM",
    )

    ltak_to = value_set(
        sources.get("LTAK", pd.DataFrame()),
        "TANUM",
    )

    add(
        "LTAP.TANUM -> LTAK.TANUM",
        "LTAP",
        ltap_to,
        "LTAK",
        ltak_to,
    )

    # Batch coverage from current quant inventory.
    lqua_batches = {
        f"{m}|{b}"
        for m, b in zip(
            clean_series(
                sources.get("LQUA", pd.DataFrame()).get(
                    "MATNR",
                    pd.Series(dtype=str),
                )
            ),
            clean_series(
                sources.get("LQUA", pd.DataFrame()).get(
                    "CHARG",
                    pd.Series(dtype=str),
                )
            ),
        )
        if m and b
    }

    batch_master = set()

    for source in ["MCHA", "MCH1", "MCHB"]:
        df = sources.get(source, pd.DataFrame())
        if "MATNR" in df.columns and "CHARG" in df.columns:
            for m, b in zip(
                clean_series(df["MATNR"]),
                clean_series(df["CHARG"]),
            ):
                if m and b:
                    batch_master.add(f"{m}|{b}")

    add(
        "Current Quant Material+Batch -> Batch Master",
        "LQUA",
        lqua_batches,
        "MCHA/MCH1/MCHB",
        batch_master,
    )

    return pd.DataFrame(rows)


def build_material_universe(sources):
    lqua = value_set(sources.get("LQUA", pd.DataFrame()), "MATNR")
    ltap = value_set(sources.get("LTAP", pd.DataFrame()), "MATNR")
    delivery = value_set(
        sources.get("LIKP_LIPS", pd.DataFrame()),
        "MATNR",
    )

    mara = value_set(sources.get("MARA", pd.DataFrame()), "MATNR")
    marm = value_set(sources.get("MARM", pd.DataFrame()), "MATNR")
    mlgn = value_set(sources.get("MLGN", pd.DataFrame()), "MATNR")
    mlgt = value_set(sources.get("MLGT", pd.DataFrame()), "MATNR")

    universe = sorted(lqua | ltap | delivery)

    rows = []

    for material in universe:
        rows.append({
            "MATNR": material,
            "current_inventory": material in lqua,
            "execution_history": material in ltap,
            "delivery_activity": material in delivery,
            "has_MARA": material in mara,
            "has_MARM": material in marm,
            "has_MLGN": material in mlgn,
            "has_MLGT": material in mlgt,
        })

    return pd.DataFrame(rows)


def build_delivery_profile(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "VBELN" not in df.columns:
        return pd.DataFrame()

    working = df.copy()

    for col in [
        "VBELN", "POSNR", "LFART", "MATNR", "WERKS",
        "LGORT", "VGBEL", "VGBEL_REF", "VGTYP",
    ]:
        if col in working.columns:
            working[col] = clean_series(working[col])

    # Aggregate at delivery level while preserving useful process clues.
    grouped = []

    for delivery, group in working.groupby("VBELN", dropna=False):
        if not str(delivery).strip():
            continue

        grouped.append({
            "delivery": delivery,
            "delivery_type": (
                group["LFART"].replace("", pd.NA).dropna().iloc[0]
                if "LFART" in group.columns
                and group["LFART"].replace("", pd.NA).notna().any()
                else ""
            ),
            "items": int(len(group)),
            "materials": (
                int(group["MATNR"].replace("", pd.NA).nunique())
                if "MATNR" in group.columns
                else 0
            ),
            "plants": (
                ",".join(sorted(set(
                    group["WERKS"].replace("", pd.NA).dropna().astype(str)
                )))
                if "WERKS" in group.columns
                else ""
            ),
            "reference_documents": (
                len(
                    value_set(group, "VGBEL")
                    | value_set(group, "VGBEL_REF")
                )
            ),
            "actual_gm_dates": (
                len(value_set(group, "WADAT_IST"))
            ),
        })

    return pd.DataFrame(grouped)


def build_batch_shelf_life_profile(sources):
    rows = []

    for source, fields in {
        "MARA": {
            "XCHPF": "Batch managed",
            "MHDHB": "Total shelf life",
            "MHDRZ": "Minimum remaining shelf life",
        },
        "LQUA": {
            "CHARG": "Current quant has batch",
            "WDATU": "Goods receipt / stock age date",
        },
        "MCHA": {
            "VFDAT": "Shelf-life expiration date",
            "HSDAT": "Production/manufacture date",
        },
        "MCH1": {
            "VFDAT": "Shelf-life expiration date",
            "HSDAT": "Production/manufacture date",
        },
    }.items():
        df = sources.get(source, pd.DataFrame())

        if df.empty:
            continue

        for field, meaning in fields.items():
            rows.append({
                "source": source,
                "field": field,
                "meaning": meaning,
                "present": field in df.columns,
                "populated_rows": populated_count(df, field),
                "total_rows": len(df),
                "population_pct": (
                    pct(populated_count(df, field), len(df))
                    if field in df.columns
                    else 0.0
                ),
            })

    return pd.DataFrame(rows)


def build_slotting_readiness(sources):
    tests = [
        ("Current quant identity", "LQUA", "LQNUM"),
        ("Current material", "LQUA", "MATNR"),
        ("Current location", "LQUA", "LGPLA"),
        ("Current quantity", "LQUA", "VERME"),
        ("Batch", "LQUA", "CHARG"),
        ("Stock category", "LQUA", "BESTQ"),
        ("Material type", "MARA", "MTART"),
        ("Material group", "MARA", "MATKL"),
        ("Gross weight", "MARA", "BRGEW"),
        ("Material volume", "MARA", "VOLUM"),
        ("Batch-managed indicator", "MARA", "XCHPF"),
        ("Total shelf life", "MARA", "MHDHB"),
        ("Minimum remaining shelf life", "MARA", "MHDRZ"),
        ("Alternative UOM", "MARM", "MEINH"),
        ("UOM conversion numerator", "MARM", "UMREZ"),
        ("UOM conversion denominator", "MARM", "UMREN"),
        ("Length", "MARM", "LAENG"),
        ("Width", "MARM", "BREIT"),
        ("Height", "MARM", "HOEHE"),
        ("Fixed bin", "MLGT", "LGPLA"),
        ("Maximum bin quantity", "MLGT", "LPMAX"),
        ("Minimum bin quantity", "MLGT", "LPMIN"),
        ("Replenishment quantity", "MLGT", "NSMNG"),
        ("Rounding quantity", "MLGT", "RDMNG"),
        ("Bin type", "LAGP", "LPTYP"),
        ("Maximum quants", "LAGP", "MAXQU"),
        ("Putaway block", "LAGP", "SKZUE"),
        ("Removal block", "LAGP", "SKZUA"),
        ("SLED / expiration", "MCHA", "VFDAT"),
        ("Manufacture date", "MCHA", "HSDAT"),
    ]

    rows = []

    for concept, source, field in tests:
        df = sources.get(source, pd.DataFrame())
        present = not df.empty and field in df.columns
        populated = populated_count(df, field) if present else 0
        total = len(df) if not df.empty else 0

        rows.append({
            "capability": concept,
            "source": source,
            "field": field,
            "source_loaded": not df.empty,
            "field_present": present,
            "population_pct": pct(populated, total) if present else 0.0,
            "readiness": (
                "READY"
                if present and populated > 0
                else (
                    "FIELD_EMPTY"
                    if present
                    else (
                        "SOURCE_MISSING"
                        if df.empty
                        else "FIELD_MISSING"
                    )
                )
            ),
        })

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(raw_root: Path, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)

    discovered = discover_files(raw_root)
    selected = select_files(discovered)

    pd.DataFrame([
        {
            k: (
                str(v)
                if k == "path"
                else v
            )
            for k, v in rec.items()
        }
        for rec in selected
    ]).drop(columns=["path"], errors="ignore").to_csv(
        output_dir / "discovered_files.csv",
        index=False,
    )

    sources, read_log = load_sources(selected)

    pd.DataFrame(read_log).to_csv(
        output_dir / "file_read_log.csv",
        index=False,
    )

    source_profiles = pd.DataFrame([
        source_profile(source, df)
        for source, df in sources.items()
    ])

    source_profiles.to_csv(
        output_dir / "source_profile.csv",
        index=False,
    )

    completeness = build_completeness(sources)
    completeness.to_csv(
        output_dir / "field_completeness.csv",
        index=False,
    )

    relationships = relationship_quality(sources)
    relationships.to_csv(
        output_dir / "relationship_quality.csv",
        index=False,
    )

    material_universe = build_material_universe(sources)
    material_universe.to_csv(
        output_dir / "material_universe_profile.csv",
        index=False,
    )

    delivery_profile = build_delivery_profile(
        sources.get(
            "LIKP_LIPS",
            pd.DataFrame(),
        )
    )

    delivery_profile.to_csv(
        output_dir / "delivery_profile.csv",
        index=False,
    )

    shelf_profile = build_batch_shelf_life_profile(sources)
    shelf_profile.to_csv(
        output_dir / "batch_shelf_life_profile.csv",
        index=False,
    )

    slotting = build_slotting_readiness(sources)
    slotting.to_csv(
        output_dir / "slotting_readiness.csv",
        index=False,
    )

    summary = {
        "raw_root": str(raw_root),
        "output_dir": str(output_dir),
        "files_discovered": len(discovered),
        "files_selected": len(selected),
        "sources_loaded": sorted(sources.keys()),
        "source_rows": {
            source: len(df)
            for source, df in sources.items()
        },
        "material_universe_count": len(material_universe),
        "delivery_count": len(delivery_profile),
        "read_errors": sum(
            1
            for row in read_log
            if row["status"] == "ERROR"
        ),
        "important_notes": [
            "Raw files under data/SAP are read-only inputs and are never changed.",
            "Final Excel exports are preferred over *_staging.csv files to avoid double counting.",
            "Split extracts such as LTAP_1/LTAP_2 and *_part1/*_part2 are combined automatically.",
            "LIKP_LIPS combined SE16H-style views are supported.",
            "SAP Quant remains visible as source identity; the future canonical product object is InventorySegment.",
            "FIFO and FEFO readiness are profiled separately: FIFO can use receipt/stock-age dates, while FEFO requires shelf-life/expiration data.",
        ],
    }

    (output_dir / "production_profile_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    # Human-readable summary
    lines = [
        "# PA2 SAP Production Data Profile",
        "",
        f"Raw folder: `{raw_root}`",
        f"Sources loaded: {', '.join(summary['sources_loaded'])}",
        f"Material universe: {summary['material_universe_count']:,}",
        f"Deliveries: {summary['delivery_count']:,}",
        f"Read errors: {summary['read_errors']}",
        "",
        "## Source row counts",
        "",
    ]

    for source, count in sorted(summary["source_rows"].items()):
        lines.append(f"- {source}: {count:,}")

    if not relationships.empty:
        lines += ["", "## Relationship quality", ""]
        for row in relationships.itertuples():
            lines.append(
                f"- {row.relationship}: {row.match_pct:.2f}% "
                f"({row.matched:,}/{row.child_distinct:,})"
            )

    if not slotting.empty:
        ready = int((slotting["readiness"] == "READY").sum())
        lines += [
            "",
            "## Slotting readiness",
            "",
            f"- Ready capabilities: {ready}/{len(slotting)}",
        ]

    (output_dir / "PROFILE_README.md").write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Profile the complete PA2 offline SAP production extraction folder."
        )
    )

    parser.add_argument(
        "--raw-root",
        default=r"data\SAP",
        help=r"Raw SAP extraction root. Default: data\SAP",
    )

    parser.add_argument(
        "--output-dir",
        default=r"work\PA2\production\profile",
        help=r"Profile output directory.",
    )

    args = parser.parse_args()

    raw_root = Path(args.raw_root)

    if not raw_root.exists():
        print(
            f"ERROR: Raw folder not found: {raw_root}",
            file=sys.stderr,
        )
        raise SystemExit(2)

    run(
        raw_root,
        Path(args.output_dir),
    )


if __name__ == "__main__":
    main()
