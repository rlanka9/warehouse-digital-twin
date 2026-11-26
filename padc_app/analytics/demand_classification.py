from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import json
import pandas as pd

from padc_app.domain.models import WarehouseEvent


@dataclass
class DemandClassificationResult:
    materials: pd.DataFrame
    summary: dict


def classify_materials(events: list[WarehouseEvent], abc_a=0.80, abc_b=0.95, xyz_x_cv=0.50, xyz_y_cv=1.00):
    data = defaultdict(lambda: {"picks": 0, "qty": 0.0, "dates": [], "bins": set(), "types": set()})
    for e in events:
        if not e.material:
            continue
        r = data[e.material]
        r["picks"] += 1
        r["qty"] += max(float(e.quantity or 0), 0.0)
        if e.timestamp is not None:
            r["dates"].append(e.timestamp)
        if e.source_bin:
            r["bins"].add(f"{e.source_type}/{e.source_bin}")
        if e.source_type:
            r["types"].add(e.source_type)

    rows = []
    for material, r in data.items():
        if r["dates"]:
            s = pd.Series(r["dates"], dtype="datetime64[ns]")
            months = pd.period_range(s.min().to_period("M"), s.max().to_period("M"), freq="M")
            counts = s.dt.to_period("M").value_counts().reindex(months, fill_value=0)
            mean = float(counts.mean())
            cv = float(counts.std(ddof=0) / mean) if mean else None
            active_months = int((counts > 0).sum())
        else:
            mean, cv, active_months = 0.0, None, 0
        rows.append({
            "material": material,
            "pick_count": r["picks"],
            "pick_quantity": round(r["qty"], 3),
            "unique_source_bins": len(r["bins"]),
            "storage_types": ",".join(sorted(r["types"])),
            "active_months": active_months,
            "mean_monthly_picks": round(mean, 3),
            "monthly_cv": round(cv, 4) if cv is not None else None,
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return DemandClassificationResult(df, {"materials": 0})

    df = df.sort_values(["pick_count", "material"], ascending=[False, True]).reset_index(drop=True)
    total = float(df["pick_count"].sum())
    df["pick_share_pct"] = df["pick_count"] / total * 100 if total else 0
    df["cumulative_pick_share"] = df["pick_count"].cumsum() / total if total else 0
    df["abc_class"] = df["cumulative_pick_share"].apply(lambda x: "A" if x <= abc_a else ("B" if x <= abc_b else "C"))
    df["xyz_class"] = df["monthly_cv"].apply(lambda x: "Z" if pd.isna(x) else ("X" if x <= xyz_x_cv else ("Y" if x <= xyz_y_cv else "Z")))
    df["abc_xyz"] = df["abc_class"] + df["xyz_class"]

    summary = {
        "materials": len(df),
        "total_picks": int(total),
        "abc_counts": df["abc_class"].value_counts().to_dict(),
        "xyz_counts": df["xyz_class"].value_counts().to_dict(),
        "abc_xyz_counts": df["abc_xyz"].value_counts().to_dict(),
        "thresholds": {"abc_a": abc_a, "abc_b": abc_b, "xyz_x_cv": xyz_x_cv, "xyz_y_cv": xyz_y_cv},
    }
    return DemandClassificationResult(df, summary)


def export_classification(result: DemandClassificationResult, output_dir):
    output = Path(output_dir); output.mkdir(parents=True, exist_ok=True)
    csv_path = output / "material_abc_xyz.csv"
    json_path = output / "material_abc_xyz_summary.json"
    result.materials.to_csv(csv_path, index=False)
    json_path.write_text(json.dumps(result.summary, indent=2), encoding="utf-8")
    return {"materials": csv_path, "summary": json_path}
