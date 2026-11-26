from __future__ import annotations

from pathlib import Path
from collections import defaultdict
from datetime import datetime
import argparse
import hashlib
import json
import re
import time

import pandas as pd


SUPPORTED = {".xlsx", ".xls", ".csv"}

SOURCE_PATTERNS = [
    ("INBOUND_DELIVERY", [r"^INBOUND[_ \-]?DELIVER(?:Y|IES).*"]),
    ("OUTBOUND_DELIVERY", [r"^OUTBOUND[_ \-]?DELIVER(?:Y|IES).*"]),
    ("LIKP_LIPS", [r"^LIKP[_ \-]?LIPS.*", r"^LIPS[_ \-]?LIKP.*"]),
]

for t in [
    "LAGP", "LQUA", "LTAK", "LTAP", "MARA", "MARM", "MLGN", "MLGT",
    "T300", "T301", "MCHA", "MCH1", "MCHB", "LEIN",
    "MKPF", "MSEG", "VBFA", "EKKO", "EKPO", "VBAK", "VBAP"
]:
    SOURCE_PATTERNS.append((t, [rf"^{t}(?:_| |\-|$).*"]))


ALIASES = {
    "Warehouse No.": "LGNUM",
    "Warehouse No": "LGNUM",
    "Warehouse Number": "LGNUM",
    "WhN": "LGNUM",

    "Storage Type": "LGTYP",
    "Storage Bin": "LGPLA",
    "Storage Location": "LGORT",
    "SLoc": "LGORT",

    "Material": "MATNR",
    "Plant": "WERKS",
    "Plnt": "WERKS",
    "Batch": "CHARG",
    "Quant": "LQNUM",

    "Delivery": "VBELN",
    "Item": "POSNR",
    "Delivery Type": "LFART",
    "DlvTy": "LFART",

    "Act. Gds Mvmnt Date": "WADAT_IST",
    "Actual Goods Movement Date": "WADAT_IST",
    "Ac.GI date": "WADAT_IST",
    "Pl.GI date": "WADAT",

    "Delivery quantity": "LFIMG",
    "Actual delivery qty": "LGMNG",

    "Originating document": "VGBEL",
    "Reference document": "VGBEL_REF",
    "Reference item": "VGPOS_REF",
    "Reference": "VGBEL_REF",
    "SD document categ.": "VGTYP",

    "SOrg.": "VKORG",
    "SU": "VRKME",
    "BUn": "MEINS",

    "Transfer Order": "TANUM",
    "Transfer order": "TANUM",
    "Transfer order item": "TAPOS",

    "Confirmation date": "QDATU",
    "Confirmation time": "QZEIT",

    "Source Storage Type": "VLTYP",
    "Source Storage Bin": "VLPLA",
    "Destination Storage Type": "NLTYP",
    "Destination Storage Bin": "NLPLA",

    "GR Date": "WDATU",
    "GR Number": "WENUM",
    "Goods receipt item": "WEPOS",

    "Movement Type": "BWART",
    "Purchasing Document": "EBELN",
    "Purchase Order": "EBELN",
    "PO Item": "EBELP",
}


def detect_source(path: Path) -> str | None:
    stem = path.stem.upper()

    for source, patterns in SOURCE_PATTERNS:
        if any(re.match(pattern, stem, flags=re.I) for pattern in patterns):
            return source

    return None


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    seen = defaultdict(int)
    columns = []

    for raw in [str(c).strip() for c in df.columns]:
        base = re.sub(r"\.\d+$", "", raw).strip()
        target = ALIASES.get(raw, ALIASES.get(base, raw))

        seen[target] += 1
        columns.append(
            target if seen[target] == 1 else f"{target}__{seen[target]}"
        )

    df.columns = columns
    return df


def fingerprint(path: Path) -> str:
    stat = path.stat()
    raw = f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def read_source(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return normalize_columns(
            pd.read_csv(
                path,
                dtype=str,
                keep_default_na=False,
                low_memory=False,
            )
        )

    frames = []
    workbook = pd.ExcelFile(path)

    for sheet in workbook.sheet_names:
        df = pd.read_excel(
            path,
            sheet_name=sheet,
            dtype=str,
            engine="openpyxl",
        ).fillna("")

        if df.empty:
            continue

        df = normalize_columns(df)
        df["_source_sheet"] = sheet
        frames.append(df)

    return (
        pd.concat(frames, ignore_index=True, sort=False)
        if frames
        else pd.DataFrame()
    )


def discover(raw_root: Path) -> list[dict]:
    records = []

    for path in raw_root.rglob("*"):
        if not path.is_file():
            continue

        if path.suffix.lower() not in SUPPORTED:
            continue

        source = detect_source(path)
        if not source:
            continue

        records.append({
            "source": source,
            "path": path,
            "relative_path": str(path.relative_to(raw_root)),
            "is_staging": "_staging" in path.stem.lower(),
        })

    grouped = defaultdict(list)

    for rec in records:
        grouped[rec["source"]].append(rec)

    selected = []

    for source, group in grouped.items():
        final = [r for r in group if not r["is_staging"]]
        selected.extend(final if final else group)

    return sorted(
        selected,
        key=lambda r: (r["source"], r["relative_path"].lower()),
    )


def load_cache(cache_path: Path) -> dict:
    if not cache_path.exists():
        return {}

    try:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main():
    parser = argparse.ArgumentParser(
        description="Step 44A: Stage SAP Excel/CSV extracts to cached Parquet."
    )

    parser.add_argument("--raw-root", default=r"data\SAP")
    parser.add_argument(
        "--staging-dir",
        default=r"work\PA2\production\staging",
    )
    parser.add_argument(
        "--source",
        action="append",
        help=(
            "Only rebuild this logical source. "
            "Can be repeated, e.g. --source INBOUND_DELIVERY"
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore cache for selected source(s).",
    )

    args = parser.parse_args()

    raw_root = Path(args.raw_root)
    staging_dir = Path(args.staging_dir)

    if not raw_root.exists():
        raise SystemExit(f"Raw SAP folder not found: {raw_root}")

    staging_dir.mkdir(parents=True, exist_ok=True)

    records = discover(raw_root)

    if args.source:
        wanted = {s.upper() for s in args.source}
        records = [
            r for r in records
            if r["source"].upper() in wanted
        ]

    if not records:
        raise SystemExit("No matching SAP files found.")

    cache_path = staging_dir / "_stage_cache.json"
    cache = load_cache(cache_path)

    staged_parts = defaultdict(list)
    manifest = []

    started = time.perf_counter()

    print(
        "Selected source(s): "
        + (", ".join(args.source) if args.source else "ALL")
    )
    print(f"Found {len(records)} raw file(s).\n")

    for index, rec in enumerate(records, start=1):
        source = rec["source"]
        path = rec["path"]
        relative = rec["relative_path"]

        fp = fingerprint(path)

        part_dir = staging_dir / "_parts" / source
        part_dir.mkdir(parents=True, exist_ok=True)

        safe_name = re.sub(
            r"[^A-Za-z0-9_.-]+",
            "_",
            path.stem,
        )

        part_path = part_dir / f"{safe_name}.parquet"

        if (
            not args.force
            and cache.get(relative, {}).get("fingerprint") == fp
            and part_path.exists()
        ):
            prior = cache[relative]
            print(
                f"[{index}/{len(records)}] SKIP {relative} "
                f"({prior.get('rows', 0):,} rows cached)"
            )

            staged_parts[source].append(part_path)
            manifest.append({
                "source": source,
                "raw_file": relative,
                "status": "CACHED",
                "rows": prior.get("rows", 0),
            })
            continue

        print(
            f"[{index}/{len(records)}] READ {relative} ...",
            flush=True,
        )

        t0 = time.perf_counter()

        try:
            df = read_source(path)
            read_seconds = time.perf_counter() - t0

            if df.empty:
                print(f"           EMPTY ({read_seconds:.1f}s)")
                manifest.append({
                    "source": source,
                    "raw_file": relative,
                    "status": "EMPTY",
                    "rows": 0,
                })
                continue

            df["_source_file"] = relative

            tw = time.perf_counter()
            df.to_parquet(part_path, index=False)
            write_seconds = time.perf_counter() - tw

            print(
                f"           {len(df):,} rows, {len(df.columns):,} cols "
                f"read {read_seconds:.1f}s + parquet {write_seconds:.1f}s"
            )

            cache[relative] = {
                "fingerprint": fp,
                "rows": len(df),
                "columns": len(df.columns),
                "updated_at": datetime.now().isoformat(timespec="seconds"),
            }

            staged_parts[source].append(part_path)

            manifest.append({
                "source": source,
                "raw_file": relative,
                "status": "OK",
                "rows": len(df),
                "columns": len(df.columns),
            })

            del df

        except Exception as exc:
            print(f"           ERROR: {exc}")

            manifest.append({
                "source": source,
                "raw_file": relative,
                "status": "ERROR",
                "rows": 0,
                "error": str(exc),
            })

    cache_path.write_text(
        json.dumps(cache, indent=2),
        encoding="utf-8",
    )

    pd.DataFrame(manifest).to_csv(
        staging_dir / "staging_manifest_latest.csv",
        index=False,
    )

    print("\nMerging selected source parts...")

    rebuilt_sources = []

    for source, parts in sorted(staged_parts.items()):
        frames = [
            pd.read_parquet(part)
            for part in parts
            if part.exists()
        ]

        if not frames:
            continue

        merged = pd.concat(
            frames,
            ignore_index=True,
            sort=False,
        )

        target = staging_dir / f"{source}.parquet"
        merged.to_parquet(target, index=False)

        print(
            f"  {source:20s} -> {len(merged):>10,} rows"
        )

        rebuilt_sources.append(source)

        del merged
        del frames

    summary = {
        "selected_sources": args.source if args.source else ["ALL"],
        "raw_files_selected": len(records),
        "sources_rebuilt": rebuilt_sources,
        "force": args.force,
        "total_seconds": round(time.perf_counter() - started, 2),
        "errors": sum(
            1 for row in manifest
            if row["status"] == "ERROR"
        ),
    }

    (staging_dir / "staging_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\nDONE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
