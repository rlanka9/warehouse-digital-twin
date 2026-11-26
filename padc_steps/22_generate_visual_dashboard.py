from __future__ import annotations

from pathlib import Path
import argparse
import html
import json

import matplotlib.pyplot as plt
import pandas as pd


def load_json(path: str | None) -> dict:
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def save_bar(
    frame: pd.DataFrame,
    label_col: str,
    value_col: str,
    title: str,
    ylabel: str,
    path: Path,
    top_n: int | None = None,
    horizontal: bool = False,
):
    if frame.empty:
        return

    data = frame.copy()
    if top_n:
        data = data.head(top_n)

    fig, ax = plt.subplots(figsize=(10, 6))

    if horizontal:
        data = data.iloc[::-1]
        ax.barh(data[label_col].astype(str), data[value_col])
        ax.set_xlabel(ylabel)
    else:
        ax.bar(data[label_col].astype(str), data[value_col])
        ax.set_ylabel(ylabel)
        ax.tick_params(axis="x", rotation=45)

    ax.set_title(title)
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def save_pick_map(
    parsed_bins: pd.DataFrame,
    travel_bins: pd.DataFrame,
    path: Path,
):
    if parsed_bins.empty or travel_bins.empty:
        return

    left = parsed_bins.copy()
    right = travel_bins.copy()

    for col in ("storage_type", "storage_bin"):
        left[col] = left[col].astype(str)
        right[col] = right[col].astype(str)

    merged = left.merge(
        right[
            [
                "storage_type",
                "storage_bin",
                "pick_count",
                "travel_burden_ft",
            ]
        ],
        on=["storage_type", "storage_bin"],
        how="left",
    )

    merged["pick_count"] = (
        pd.to_numeric(merged["pick_count"], errors="coerce")
        .fillna(0)
    )
    merged["travel_burden_ft"] = (
        pd.to_numeric(
            merged["travel_burden_ft"],
            errors="coerce",
        )
        .fillna(0)
    )

    active = merged[merged["pick_count"] > 0].copy()

    fig, ax = plt.subplots(figsize=(14, 8))

    # Warehouse background.
    ax.scatter(
        merged["x"],
        merged["y"],
        s=2,
        alpha=0.12,
        label="Warehouse bins",
    )

    if not active.empty:
        sizes = 15 + active["pick_count"] * 10
        ax.scatter(
            active["x"],
            active["y"],
            s=sizes,
            alpha=0.65,
            label="Picked bins",
        )

    # Zone labels at median coordinates.
    if "zone" in merged.columns:
        for zone, group in merged.groupby("zone"):
            if not len(group):
                continue
            ax.text(
                group["x"].median(),
                group["y"].median(),
                str(zone),
                fontsize=13,
                fontweight="bold",
                ha="center",
                va="center",
            )

    ax.set_title(
        "PADC Warehouse Pick-Density Map\n"
        "Bubble size = historical outbound pick frequency"
    )
    ax.set_xlabel("Derived X position (ft)")
    ax.set_ylabel("Derived Y position (ft)")
    ax.legend()
    ax.grid(alpha=0.15)
    fig.tight_layout()
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def save_baseline_vs_scenario(
    baseline: dict,
    scenario: dict,
    path: Path,
):
    if not baseline or not scenario:
        return

    values = pd.DataFrame(
        [
            {
                "Metric": "Distance (kft)",
                "Baseline": baseline.get(
                    "total_distance_ft",
                    scenario.get(
                        "baseline_total_distance_ft",
                        0,
                    ),
                )
                / 1000,
                "Optimized": scenario.get(
                    "scenario_total_distance_ft",
                    0,
                )
                / 1000,
            },
            {
                "Metric": "Work hours",
                "Baseline": baseline.get(
                    "total_work_seconds",
                    scenario.get(
                        "baseline_work_seconds",
                        0,
                    ),
                )
                / 3600,
                "Optimized": scenario.get(
                    "scenario_work_seconds",
                    0,
                )
                / 3600,
            },
            {
                "Metric": "Picks / labor hr",
                "Baseline": baseline.get(
                    "picks_per_labor_hour",
                    scenario.get(
                        "baseline_picks_per_labor_hour",
                        0,
                    ),
                ),
                "Optimized": scenario.get(
                    "scenario_picks_per_labor_hour",
                    0,
                ),
            },
        ]
    )

    fig, ax = plt.subplots(figsize=(10, 6))

    positions = range(len(values))
    width = 0.36

    ax.bar(
        [x - width / 2 for x in positions],
        values["Baseline"],
        width=width,
        label="Baseline",
    )
    ax.bar(
        [x + width / 2 for x in positions],
        values["Optimized"],
        width=width,
        label="Optimized",
    )

    ax.set_xticks(list(positions))
    ax.set_xticklabels(values["Metric"])
    ax.set_title("Baseline vs Optimized Scenario")
    ax.legend()
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def fmt(value, decimals=1):
    try:
        return f"{float(value):,.{decimals}f}"
    except Exception:
        return "-"


def build_html(
    output_dir: Path,
    baseline: dict,
    scenario: dict,
    heatmap_summary: dict,
    classification_summary: dict,
    congestion_summary: dict,
):
    distance_reduction = scenario.get(
        "gross_distance_reduction_pct",
        0,
    )
    work_reduction = scenario.get(
        "work_time_reduction_pct",
        0,
    )
    baseline_pph = scenario.get(
        "baseline_picks_per_labor_hour",
        baseline.get("picks_per_labor_hour", 0),
    )
    scenario_pph = scenario.get(
        "scenario_picks_per_labor_hour",
        baseline_pph,
    )

    cards = [
        (
            "Outbound picks",
            f"{int(baseline.get('pick_event_count', baseline.get('event_count', 0))):,}",
            "Historical SAP WM picks",
        ),
        (
            "Baseline travel",
            f"{fmt(baseline.get('total_distance_ft', 0) / 1000, 1)}k ft",
            "Graph-modeled travel",
        ),
        (
            "Travel reduction",
            f"{fmt(distance_reduction, 2)}%",
            "25-material what-if scenario",
        ),
        (
            "Work-time reduction",
            f"{fmt(work_reduction, 2)}%",
            "Travel + handling model",
        ),
        (
            "Baseline productivity",
            f"{fmt(baseline_pph, 2)}",
            "Picks / labor hour",
        ),
        (
            "Optimized productivity",
            f"{fmt(scenario_pph, 2)}",
            "Picks / labor hour",
        ),
    ]

    card_html = "\n".join(
        f"""
        <div class="card">
          <div class="card-title">{html.escape(title)}</div>
          <div class="card-value">{html.escape(value)}</div>
          <div class="card-note">{html.escape(note)}</div>
        </div>
        """
        for title, value, note in cards
    )

    insights = []

    if heatmap_summary:
        insights.append(
            f"Top 50 materials represent "
            f"{fmt(heatmap_summary.get('top_50_materials_share_pct', 0), 2)}% "
            f"of modeled travel burden."
        )

    if classification_summary:
        abc = classification_summary.get("abc_counts", {})
        insights.append(
            "ABC classification: "
            + ", ".join(
                f"{key}={value}"
                for key, value in abc.items()
            )
            + "."
        )

    if congestion_summary:
        peak_hour = congestion_summary.get("peak_hour")
        peak_count = congestion_summary.get(
            "peak_hour_pick_events",
            0,
        )
        if peak_hour is not None:
            insights.append(
                f"Peak modeled pick hour: {peak_hour:02d}:00 "
                f"with {peak_count:,} pick events."
            )

    insight_html = "".join(
        f"<li>{html.escape(text)}</li>"
        for text in insights
    )

    charts = [
        (
            "Warehouse Pick Density",
            "warehouse_pick_density.png",
            "Bubble size represents outbound pick frequency. "
            "Coordinates remain provisional until the physical layout is validated.",
        ),
        (
            "Travel Burden by Zone",
            "travel_by_zone.png",
            "Where total modeled travel is concentrated.",
        ),
        (
            "Travel Burden by Storage Type",
            "travel_by_storage_type.png",
            "Travel contribution by SAP WM storage type.",
        ),
        (
            "Top Materials by Travel Burden",
            "top_materials.png",
            "Best initial candidates for slotting analysis.",
        ),
        (
            "Top Aisles by Travel Burden",
            "top_aisles.png",
            "Aisles driving the highest modeled travel burden.",
        ),
        (
            "Baseline vs Optimized",
            "baseline_vs_optimized.png",
            "Impact of the current virtual slotting scenario.",
        ),
    ]

    chart_html = ""
    for title, filename, note in charts:
        if (output_dir / filename).exists():
            chart_html += f"""
            <section class="panel">
              <h2>{html.escape(title)}</h2>
              <img src="{html.escape(filename)}" alt="{html.escape(title)}">
              <p>{html.escape(note)}</p>
            </section>
            """

    page = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>PADC Warehouse Digital Twin</title>
<style>
body {{
    font-family: Segoe UI, Arial, sans-serif;
    margin: 0;
    background: #f4f6f8;
    color: #1f2937;
}}
header {{
    padding: 34px 42px 22px;
    background: #ffffff;
    border-bottom: 1px solid #e5e7eb;
}}
header h1 {{
    margin: 0 0 6px;
    font-size: 30px;
}}
header p {{
    margin: 0;
    color: #6b7280;
}}
.container {{
    max-width: 1450px;
    margin: auto;
    padding: 28px 36px 50px;
}}
.cards {{
    display: grid;
    grid-template-columns: repeat(3, minmax(220px, 1fr));
    gap: 18px;
    margin-bottom: 24px;
}}
.card {{
    background: white;
    border-radius: 12px;
    padding: 20px 22px;
    box-shadow: 0 2px 10px rgba(0,0,0,.05);
}}
.card-title {{
    font-size: 14px;
    color: #6b7280;
}}
.card-value {{
    font-size: 30px;
    font-weight: 700;
    margin: 6px 0;
}}
.card-note {{
    font-size: 12px;
    color: #9ca3af;
}}
.panel {{
    background: white;
    border-radius: 12px;
    padding: 20px;
    margin: 18px 0;
    box-shadow: 0 2px 10px rgba(0,0,0,.05);
}}
.panel img {{
    width: 100%;
    max-height: 720px;
    object-fit: contain;
}}
.panel p {{
    color: #6b7280;
}}
.insights {{
    background: white;
    border-radius: 12px;
    padding: 18px 26px;
    margin-bottom: 22px;
    box-shadow: 0 2px 10px rgba(0,0,0,.05);
}}
footer {{
    color: #6b7280;
    font-size: 12px;
    margin-top: 30px;
}}
@media (max-width: 900px) {{
    .cards {{
        grid-template-columns: 1fr;
    }}
}}
</style>
</head>
<body>
<header>
  <h1>PADC Warehouse Digital Twin</h1>
  <p>SAP WM historical replay · Spatial graph · Slotting what-if simulation</p>
</header>
<div class="container">
  <div class="cards">
    {card_html}
  </div>

  <div class="insights">
    <h2>Current Insights</h2>
    <ul>{insight_html}</ul>
  </div>

  {chart_html}

  <footer>
    Distances are modeled estimates. Bin parsing, zone distances and physical
    warehouse geometry should be calibrated against the actual facility layout
    before using absolute values for operational commitments.
  </footer>
</div>
</body>
</html>
"""

    path = output_dir / "index.html"
    path.write_text(page, encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(
        description="Stage 22: Generate PADC warehouse visual dashboard."
    )

    parser.add_argument("--heatmap-dir", required=True)
    parser.add_argument("--parsed-bins", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--scenario")
    parser.add_argument("--classification-dir")
    parser.add_argument("--congestion-dir")
    parser.add_argument("--output-dir", required=True)

    args = parser.parse_args()

    heatmap_dir = Path(args.heatmap_dir)
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)

    travel_bins = pd.read_csv(
        heatmap_dir / "travel_by_bin.csv",
        dtype={"storage_type": str, "storage_bin": str},
    )
    travel_material = pd.read_csv(
        heatmap_dir / "travel_by_material.csv",
        dtype={"material": str},
    )
    travel_aisle = pd.read_csv(
        heatmap_dir / "travel_by_aisle.csv"
    )
    travel_zone = pd.read_csv(
        heatmap_dir / "travel_by_zone.csv"
    )
    travel_storage = pd.read_csv(
        heatmap_dir / "travel_by_storage_type.csv",
        dtype={"storage_type": str},
    )
    parsed_bins = pd.read_csv(
        args.parsed_bins,
        dtype={"storage_type": str, "storage_bin": str},
    )

    baseline = load_json(args.baseline)
    scenario = load_json(args.scenario)

    heatmap_summary = load_json(
        str(heatmap_dir / "travel_heatmap_summary.json")
    )

    classification_summary = {}
    if args.classification_dir:
        classification_summary = load_json(
            str(
                Path(args.classification_dir)
                / "material_abc_xyz_summary.json"
            )
        )

    congestion_summary = {}
    if args.congestion_dir:
        congestion_summary = load_json(
            str(
                Path(args.congestion_dir)
                / "congestion_summary.json"
            )
        )

    save_pick_map(
        parsed_bins,
        travel_bins,
        output / "warehouse_pick_density.png",
    )

    save_bar(
        travel_zone,
        "zone",
        "travel_burden_ft",
        "Travel Burden by Zone",
        "Travel burden (ft)",
        output / "travel_by_zone.png",
    )

    save_bar(
        travel_storage,
        "storage_type",
        "travel_burden_ft",
        "Travel Burden by SAP WM Storage Type",
        "Travel burden (ft)",
        output / "travel_by_storage_type.png",
    )

    save_bar(
        travel_material,
        "material",
        "travel_burden_ft",
        "Top 20 Materials by Travel Burden",
        "Travel burden (ft)",
        output / "top_materials.png",
        top_n=20,
        horizontal=True,
    )

    save_bar(
        travel_aisle,
        "aisle_key",
        "travel_burden_ft",
        "Top 20 Aisles by Travel Burden",
        "Travel burden (ft)",
        output / "top_aisles.png",
        top_n=20,
        horizontal=True,
    )

    if scenario:
        save_baseline_vs_scenario(
            baseline,
            scenario,
            output / "baseline_vs_optimized.png",
        )

    dashboard = build_html(
        output,
        baseline,
        scenario,
        heatmap_summary,
        classification_summary,
        congestion_summary,
    )

    print(
        json.dumps(
            {
                "dashboard": str(dashboard),
                "output_dir": str(output),
                "charts": [
                    path.name
                    for path in sorted(output.glob("*.png"))
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
