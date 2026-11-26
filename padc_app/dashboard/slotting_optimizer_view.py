from __future__ import annotations

from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from padc_app.dashboard.fiori_theme import (
    SAP_BLUE,
    SAP_GREEN,
    SAP_ORANGE,
    SAP_RED,
    SAP_TEAL,
    FIORI_PALETTE,
    page_title,
)


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _csv(path: Path, **kwargs):
    return pd.read_csv(path, low_memory=False, **kwargs) if path.exists() else pd.DataFrame()


def _fiori_fig(fig, height=None):
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Segoe UI, Arial", color="#32363A"),
        colorway=FIORI_PALETTE,
        margin=dict(l=20, r=20, t=45, b=25),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    if height:
        fig.update_layout(height=height)
    fig.update_xaxes(gridcolor="#EAECEE", zerolinecolor="#D9D9D9")
    fig.update_yaxes(gridcolor="#EAECEE", zerolinecolor="#D9D9D9")
    return fig


def render_slotting_optimizer(root: Path):
    page_title(
        "Slotting Optimization",
        "Rank material/bin opportunities and compare Top 10 / Top 25 / Top 50 re-slotting scenarios.",
        "Decision Support",
    )

    optimizer_dir = root / "results" / "slotting_optimizer"
    evaluated_dir = optimizer_dir / "evaluated"

    ranking_path = optimizer_dir / "slotting_opportunity_ranking.csv"
    summary_path = optimizer_dir / "slotting_opportunity_summary.json"
    comparison_path = evaluated_dir / "slotting_scenario_comparison.csv"

    ranking = _csv(
        ranking_path,
        dtype={
            "material": str,
            "source_bin": str,
            "target_bin": str,
            "source_storage_type": str,
            "source_zone": str,
            "target_zone": str,
        },
    )
    summary = _json(summary_path)
    comparison = _csv(comparison_path)

    if ranking.empty:
        st.info(
            "Stage 35 results are not available yet. Run 35_rank_slotting_opportunities.py "
            "to populate this decision page."
        )
        return

    # KPI header
    top = ranking.iloc[0]
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Ranked Opportunities", f"{len(ranking):,}")
    k2.metric(
        "Top Opportunity Saving",
        f"{float(top.get('potential_distance_saving_ft', 0)):,.0f} ft",
    )
    k3.metric(
        "Top Source Picks",
        f"{int(float(top.get('source_bin_picks', 0))):,}",
    )
    k4.metric(
        "Top Concentration",
        f"{100*float(top.get('concentration', 0)):.1f}%",
    )
    k5.metric(
        "Unique Target Bins",
        f"{int(summary.get('unique_targets_available', ranking['target_bin'].nunique())):,}",
    )

    # Scenario comparison
    st.markdown("### Scenario Comparison")

    if not comparison.empty:
        for c in [
            "scenario_moves",
            "affected_events",
            "baseline_distance_ft",
            "scenario_distance_ft",
            "distance_saving_ft",
            "travel_improvement_pct",
        ]:
            if c in comparison.columns:
                comparison[c] = pd.to_numeric(comparison[c], errors="coerce")

        s1, s2, s3, s4 = st.columns(4)

        best_row = (
            comparison.sort_values("travel_improvement_pct", ascending=False).iloc[0]
            if "travel_improvement_pct" in comparison.columns and len(comparison)
            else None
        )

        s1.metric(
            "Scenarios Evaluated",
            f"{len(comparison):,}",
        )
        s2.metric(
            "Best Scenario",
            str(best_row["scenario"]) if best_row is not None else "—",
        )
        s3.metric(
            "Best Travel Saving",
            f"{float(best_row['distance_saving_ft']):,.0f} ft"
            if best_row is not None and "distance_saving_ft" in best_row else "—",
        )
        s4.metric(
            "Best Improvement",
            f"{float(best_row['travel_improvement_pct']):.2f}%"
            if best_row is not None and "travel_improvement_pct" in best_row else "—",
        )

        left, right = st.columns([1.35, 1])

        with left:
            if {"scenario", "travel_improvement_pct"}.issubset(comparison.columns):
                fig = px.bar(
                    comparison,
                    x="scenario",
                    y="travel_improvement_pct",
                    text="travel_improvement_pct",
                    title="Travel Improvement by Re-slotting Scenario",
                    color="scenario",
                    color_discrete_sequence=FIORI_PALETTE,
                )
                fig.update_traces(
                    texttemplate="%{text:.2f}%",
                    textposition="outside",
                )
                st.plotly_chart(_fiori_fig(fig, 390), use_container_width=True)

        with right:
            if {"scenario", "affected_events"}.issubset(comparison.columns):
                fig = px.bar(
                    comparison,
                    x="scenario",
                    y="affected_events",
                    title="Historical Picks Affected",
                    color="scenario",
                    color_discrete_sequence=FIORI_PALETTE,
                )
                st.plotly_chart(_fiori_fig(fig, 390), use_container_width=True)

        display = [
            c for c in [
                "scenario",
                "scenario_moves",
                "affected_events",
                "baseline_distance_ft",
                "scenario_distance_ft",
                "distance_saving_ft",
                "travel_improvement_pct",
            ]
            if c in comparison.columns
        ]
        st.dataframe(
            comparison[display],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.warning(
            "Opportunity ranking is available, but Top 10/25/50 replay has not been evaluated yet. "
            "Run 35b_evaluate_slotting_scenarios.py."
        )

    # Opportunity portfolio
    st.markdown("### Opportunity Portfolio")

    f1, f2, f3, f4 = st.columns([1.15, 1.15, 1.35, 1.0])

    types = sorted(ranking["source_storage_type"].dropna().astype(str).unique())
    sel_types = f1.multiselect(
        "Storage Type",
        types,
        default=types,
        key="fiori_slot_type",
    )

    zones = sorted(ranking["source_zone"].dropna().astype(str).unique())
    sel_zones = f2.multiselect(
        "Source Zone",
        zones,
        default=zones,
        key="fiori_slot_zone",
    )

    min_picks = int(pd.to_numeric(ranking["source_bin_picks"], errors="coerce").max())
    min_pick_filter = f3.slider(
        "Minimum source-bin picks",
        0,
        max(min_picks, 1),
        0,
        1,
        key="fiori_slot_picks",
    )

    top_n = f4.selectbox(
        "Display",
        [10, 25, 50, 100, "All"],
        index=2,
        key="fiori_slot_topn",
    )

    filtered = ranking[
        ranking["source_storage_type"].astype(str).isin(sel_types)
        & ranking["source_zone"].astype(str).isin(sel_zones)
    ].copy()

    filtered["source_bin_picks"] = pd.to_numeric(
        filtered["source_bin_picks"], errors="coerce"
    ).fillna(0)
    filtered["potential_distance_saving_ft"] = pd.to_numeric(
        filtered["potential_distance_saving_ft"], errors="coerce"
    ).fillna(0)
    filtered["concentration"] = pd.to_numeric(
        filtered["concentration"], errors="coerce"
    ).fillna(0)

    filtered = filtered[filtered["source_bin_picks"] >= min_pick_filter]

    if top_n != "All":
        filtered = filtered.head(int(top_n))

    left, right = st.columns([1.35, 1])

    with left:
        fig = px.scatter(
            filtered,
            x="source_bin_picks",
            y="potential_distance_saving_ft",
            size="opportunity_score",
            color="source_zone",
            hover_name="material",
            hover_data={
                "source_bin": True,
                "target_bin": True,
                "source_storage_type": True,
                "concentration": ":.1%",
                "savings_per_pick_ft": ":,.0f",
                "opportunity_score": ":,.0f",
            },
            title="Pick Frequency vs Potential Travel Saving",
            color_discrete_sequence=FIORI_PALETTE,
        )
        st.plotly_chart(_fiori_fig(fig, 470), use_container_width=True)

    with right:
        top_zone = (
            filtered.groupby("source_zone", as_index=False)
            .agg(
                opportunities=("material", "count"),
                travel_saving_ft=("potential_distance_saving_ft", "sum"),
            )
            .sort_values("travel_saving_ft", ascending=False)
        )
        fig = px.bar(
            top_zone,
            x="source_zone",
            y="travel_saving_ft",
            text="opportunities",
            title="Potential Saving by Source Zone",
            color="source_zone",
            color_discrete_sequence=FIORI_PALETTE,
        )
        st.plotly_chart(_fiori_fig(fig, 470), use_container_width=True)

    cols = [
        c for c in [
            "rank",
            "material",
            "source_storage_type",
            "source_zone",
            "source_bin",
            "target_zone",
            "target_bin",
            "source_bin_picks",
            "material_total_picks",
            "concentration",
            "source_distance_ft",
            "target_distance_ft",
            "savings_per_pick_ft",
            "potential_distance_saving_ft",
            "opportunity_score",
        ]
        if c in filtered.columns
    ]
    st.dataframe(
        filtered[cols],
        use_container_width=True,
        hide_index=True,
    )

    # Top object page
    st.markdown("### Highest-Ranked Recommendation")
    rec = ranking.iloc[0]

    a, b, c, d = st.columns([1, 1, 1, 1])
    a.metric("Material", str(rec["material"]))
    b.metric("Current Bin", str(rec["source_bin"]))
    c.metric("Proposed Bin", str(rec["target_bin"]))
    d.metric(
        "Potential Saving",
        f"{float(rec['potential_distance_saving_ft']):,.0f} ft",
    )

    st.markdown(
        f"""
<div class="fiori-section">
  <span class="fiori-object-status-positive">Recommended for simulation</span>
  <p style="margin-top:.7rem">
    <b>{rec['material']}</b> is currently modeled from
    <b>{rec['source_bin']}</b> and is proposed for
    <b>{rec['target_bin']}</b>. The source bin accounts for
    <b>{100*float(rec['concentration']):.1f}%</b> of the material's historical
    picks represented in this ranking, with approximately
    <b>{float(rec['savings_per_pick_ft']):,.0f} ft</b> of modeled saving per affected pick.
  </p>
</div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("Optimization status and constraints"):
        st.markdown(
            """
**Implemented in Stage 35**
- actual historical SAP WM pick frequency,
- source-bin concentration,
- lane-network distance to pack,
- same-storage-type empty-bin candidate selection,
- Top 10 / 25 / 50 scenario generation and replay.

**Not yet enforced**
- physical bin cube/capacity,
- SKU dimensions and weight,
- replenishment frequency/capacity,
- golden-zone ergonomics,
- product compatibility / hazard rules.

Until those constraints are added, these are **digital-twin optimization candidates**, not automatic SAP relocation instructions.
"""
        )
