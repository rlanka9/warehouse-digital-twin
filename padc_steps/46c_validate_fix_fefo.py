from __future__ import annotations

from pathlib import Path
import argparse
import json
import re
import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()


def robust_sap_date(series):
    """Parse common SAP/Excel date representations without changing source raw values."""
    raw = clean(series)
    out = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns]")

    # YYYYMMDD
    m = raw.str.fullmatch(r"\d{8}", na=False)
    if m.any():
        out.loc[m] = pd.to_datetime(raw.loc[m], format="%Y%m%d", errors="coerce")

    # YYYY-MM-DD / YYYY/MM/DD
    m2 = out.isna() & raw.str.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", na=False)
    if m2.any():
        out.loc[m2] = pd.to_datetime(raw.loc[m2], errors="coerce")

    # MM/DD/YYYY and similar exported display dates.
    m3 = out.isna() & (raw != "")
    if m3.any():
        out.loc[m3] = pd.to_datetime(raw.loc[m3], errors="coerce")

    # Excel serial date fallback.
    numeric = pd.to_numeric(raw, errors="coerce")
    m4 = out.isna() & numeric.between(20000, 80000, inclusive="both")
    if m4.any():
        out.loc[m4] = pd.Timestamp("1899-12-30") + pd.to_timedelta(numeric.loc[m4], unit="D")

    return out


def main():
    ap = argparse.ArgumentParser(description="Step 46C: validate/fix FEFO date parsing in canonical PA2 inventory.")
    ap.add_argument(
        "--inventory-parquet",
        default=r"work\PA2\production\canonical\inventory\inventory_segment.parquet",
    )
    ap.add_argument(
        "--output-dir",
        default=r"work\PA2\production\canonical\inventory",
    )
    args = ap.parse_args()

    src = Path(args.inventory_parquet)
    outdir = Path(args.output_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    if not src.exists():
        raise FileNotFoundError(src)

    d = pd.read_parquet(src)
    print(f"Loaded {len(d):,} inventory segments", flush=True)

    required = ["quant_sled_bbd", "mcha_vfdat", "mch1_vfdat"]
    for c in required:
        if c not in d.columns:
            d[c] = ""

    q = clean(d["quant_sled_bbd"])
    m = clean(d["mcha_vfdat"])
    g = clean(d["mch1_vfdat"])

    # Preserve raw-source precedence.
    d["fefo_expiration_date_raw"] = ""
    d["fefo_expiration_source"] = ""

    x = q != ""
    d.loc[x, "fefo_expiration_date_raw"] = q.loc[x]
    d.loc[x, "fefo_expiration_source"] = "LQUA_SLED_BBD"

    x = (q == "") & (m != "")
    d.loc[x, "fefo_expiration_date_raw"] = m.loc[x]
    d.loc[x, "fefo_expiration_source"] = "MCHA_VFDAT"

    x = (q == "") & (m == "") & (g != "")
    d.loc[x, "fefo_expiration_date_raw"] = g.loc[x]
    d.loc[x, "fefo_expiration_source"] = "MCH1_VFDAT"

    d["fefo_expiration_date"] = robust_sap_date(d["fefo_expiration_date_raw"])

    # Keep FIFO untouched; only correct rotation flag based on successfully parsed expiry.
    if "rotation_policy" not in d.columns:
        d["rotation_policy"] = "FIFO"
    d["rotation_policy"] = "FIFO"
    d.loc[d["fefo_expiration_date"].notna(), "rotation_policy"] = "FEFO"

    raw_source_counts = d["fefo_expiration_source"].value_counts(dropna=False).to_dict()
    parsed_by_source = (
        d.assign(_parsed=d["fefo_expiration_date"].notna())
         .groupby("fefo_expiration_source", dropna=False)["_parsed"]
         .agg(["count", "sum"])
         .reset_index()
    )
    parsed_by_source["parse_pct"] = (
        parsed_by_source["sum"] / parsed_by_source["count"] * 100
    ).round(2)

    # Sample raw values for diagnosis.
    samples = {}
    for source in ["LQUA_SLED_BBD", "MCHA_VFDAT", "MCH1_VFDAT"]:
        vals = (
            d.loc[d["fefo_expiration_source"] == source, "fefo_expiration_date_raw"]
             .dropna().astype(str).str.strip()
        )
        samples[source] = vals[vals != ""].drop_duplicates().head(10).tolist()

    unresolved_raw = d[
        (clean(d["fefo_expiration_date_raw"]) != "") &
        (d["fefo_expiration_date"].isna())
    ][[
        c for c in [
            "inventory_segment_id", "material_id", "batch_id", "plant",
            "fefo_expiration_source", "fefo_expiration_date_raw"
        ] if c in d.columns
    ]].copy()

    # Write corrected inventory under same canonical filename, plus backup-safe v3.1 copy.
    corrected = outdir / "inventory_segment.parquet"
    d.to_parquet(corrected, index=False)
    d.to_csv(outdir / "inventory_segment.csv", index=False)
    d.to_parquet(outdir / "inventory_segment_v3_1.parquet", index=False)

    parsed_by_source.to_csv(outdir / "fefo_parse_quality.csv", index=False)
    unresolved_raw.to_csv(outdir / "fefo_unparsed_dates.csv", index=False)

    resolved = int(d["fefo_expiration_date"].notna().sum())
    raw_present = int((clean(d["fefo_expiration_date_raw"]) != "").sum())

    summary = {
        "inventory_segments": len(d),
        "raw_expiry_available_segments": raw_present,
        "raw_expiry_coverage_pct": round(raw_present / len(d) * 100, 2) if len(d) else 0,
        "parsed_expiry_segments": resolved,
        "parsed_expiry_coverage_pct": round(resolved / len(d) * 100, 2) if len(d) else 0,
        "unparsed_raw_expiry_segments": len(unresolved_raw),
        "source_counts": raw_source_counts,
        "source_parse_quality": parsed_by_source.to_dict(orient="records"),
        "raw_value_samples": samples,
        "precedence": [
            "LQUA SLED/BBD",
            "MCHA VFDAT using material+batch+plant",
            "MCH1 VFDAT using material+batch"
        ],
        "note": "Expiry availability is data readiness only. Step 47 determines whether FEFO is an applicable business rule for a material/inventory segment.",
        "outputs": {
            "corrected_inventory": str(corrected),
            "versioned_inventory": str(outdir / "inventory_segment_v3_1.parquet"),
            "parse_quality": str(outdir / "fefo_parse_quality.csv"),
            "unparsed_dates": str(outdir / "fefo_unparsed_dates.csv")
        }
    }

    (outdir / "fefo_validation_summary.json").write_text(
        json.dumps(summary, indent=2, default=str),
        encoding="utf-8"
    )

    print("\nSTEP 46C COMPLETE")
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
