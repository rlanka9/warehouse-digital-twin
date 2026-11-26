from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import streamlit as st

from padc_app.dashboard.fiori_theme import FIORI_PALETTE, page_title


def _fiori_fig(fig, height=None):
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        colorway=FIORI_PALETTE,
        font=dict(family="Segoe UI, Arial", color="#32363A"),
        margin=dict(l=20, r=20, t=45, b=25),
    )
    if height:
        fig.update_layout(height=height)
    return fig


def render_inventory_scenario(root: Path):
    page_title(
        "Inventory What-If",
        "Virtually relocate inventory and replay the same SAP WM pick history without changing SAP.",
        "Simulation",
    )

    out = root / "results" / "scenario"
    summary_path = out / "scenario_summary.json"
    detail_path = out / "scenario_event_detail.csv"
    bymat_path = out / "scenario_by_material.csv"

    st.markdown(
        """
<div class="fiori-section">
  <span class="fiori-object-status-positive">Simulation-only state</span>
  <span style="margin-left:.5rem;color:#6A6D70">
    SAP WM / LQUA remains the inventory system of record. Scenario moves are isolated from SAP.
  </span>
</div>
        """,
        unsafe_allow_html=True,
    )

    if not summary_path.exists():
        st.info(
            "No Stage 34 scenario result is available yet. "
            "Generate config/scenario_moves.csv and run 34_run_inventory_scenario.py."
        )
        st.code(
            "material,source_bin,target_bin\n"
            "MATNR,W114909,W020312",
            language="text",
        )
        return

    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Moves", f"{summary.get('scenario_moves', 0):,}")
    k2.metric("Affected Picks", f"{summary.get('affected_events', 0):,}")
    k3.metric("Baseline Travel", f"{summary.get('baseline_distance_ft', 0):,.0f} ft")
    k4.metric("Scenario Travel", f"{summary.get('scenario_distance_ft', 0):,.0f} ft")
    k5.metric("Distance Saved", f"{summary.get('distance_saving_ft', 0):,.0f} ft")
    k6.metric("Improvement", f"{summary.get('travel_improvement_pct', 0):.2f}%")

    left, right = st.columns([1.35, 1])

    if bymat_path.exists():
        df = pd.read_csv(bymat_path)
        if len(df):
            with left:
                st.markdown("### Benefit by Material")
                fig = px.bar(
                    df.sort_values("distance_saving_ft", ascending=False).head(30),
                    x="material",
                    y="distance_saving_ft",
                    hover_data=["affected_picks", "improvement_pct"],
                    color="improvement_pct",
                    color_continuous_scale=["#D1E8FF", "#0A6ED1"],
                )
                st.plotly_chart(_fiori_fig(fig, 410), use_container_width=True)

            with right:
                st.markdown("### Scenario Summary")
                best = df.sort_values("distance_saving_ft", ascending=False).iloc[0]
                st.metric("Best Material", str(best["material"]))
                st.metric("Affected Picks", f"{int(best['affected_picks']):,}")
                st.metric("Travel Saving", f"{float(best['distance_saving_ft']):,.0f} ft")
                st.metric("Improvement", f"{float(best['improvement_pct']):.1f}%")

            st.dataframe(
                df.sort_values("distance_saving_ft", ascending=False),
                use_container_width=True,
                hide_index=True,
            )

    if detail_path.exists():
        detail = pd.read_csv(detail_path)
        changed = detail[detail["changed"] == True] if "changed" in detail.columns else detail
        if len(changed):
            st.markdown("### Pick-Level Replay")
            st.dataframe(
                changed.sort_values("distance_saving_ft", ascending=False).head(250),
                use_container_width=True,
                hide_index=True,
            )

    with st.expander("Scenario scope"):
        st.markdown(
            """
Stage 34 currently evaluates **travel-distance impact** against the PA2 lane graph.

The scenario does **not yet** score replenishment, physical bin capacity, SKU dimensions,
weight, ergonomics, or material compatibility. Those constraints are intentionally added
in later optimizer stages rather than fabricated here.
"""
        )
