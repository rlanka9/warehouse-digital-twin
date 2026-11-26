from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import streamlit as st

try:
    from padc_app.dashboard.te_fiori_theme import page_title, FIORI_PALETTE
except Exception:
    def page_title(title,subtitle=None,kicker=None):
        st.markdown(f"## {title}")
        if subtitle: st.caption(subtitle)
    FIORI_PALETTE=["#F28C00","#0A6ED1","#07838F","#107E3E"]


def _read(path):
    return pd.read_csv(path,low_memory=False) if path.exists() else pd.DataFrame()


def _fig(fig,height=400):
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        colorway=FIORI_PALETTE,
        margin=dict(l=20,r=20,t=45,b=25),
        height=height,
    )
    return fig


def render_integrated_what_if(root:Path):
    page_title(
        "Integrated What-If Optimizer",
        "Compare demand growth, slotting and congestion trade-offs in one decision view.",
        "Step 38"
    )

    out=root/"results"/"integrated_what_if"
    comp_path=out/"integrated_scenario_comparison.csv"
    summary_path=out/"integrated_optimizer_summary.json"

    comp=_read(comp_path)

    st.info(
        "Step 38 combines demand growth with Top 10 / 25 / 50 slotting scenarios. "
        "The score rewards travel improvement and penalizes peak lane pressure and relocation effort. "
        "Physical routing is still pre-calibration until the Sep 3 warehouse visit."
    )

    if comp.empty:
        st.markdown("### Run Step 38")
        st.code(
            "python steps\\38_run_integrated_what_if.py `\n"
            "  --ltap work\\PA2\\20260101_20260801\\raw\\LTAP_OUTBOUND_PICK.csv `\n"
            "  --lane-graph work\\PA2\\20260101_20260801\\lanes\\lane_network.graphml `\n"
            "  --bin-map work\\PA2\\20260101_20260801\\lanes\\lane_bin_map.csv `\n"
            "  --slotting-dir work\\PA2\\20260101_20260801\\results\\slotting_optimizer `\n"
            "  --output-dir work\\PA2\\20260101_20260801\\results\\integrated_what_if `\n"
            "  --demand-multiplier 1.20",
            language="powershell",
        )
        return

    numeric=[
        "rank","demand_multiplier","slotting_moves","scenario_events","changed_events",
        "total_distance_ft","average_distance_per_pick_ft","picks_per_labor_hour",
        "peak_lane_traversals_per_window","travel_improvement_pct","peak_lane_change_pct",
        "move_penalty_pct","scenario_score"
    ]
    for c in numeric:
        if c in comp.columns:
            comp[c]=pd.to_numeric(comp[c],errors="coerce")

    best=comp.sort_values("rank").iloc[0]

    k1,k2,k3,k4,k5=st.columns(5)
    k1.metric("Best Scenario",str(best["scenario_name"]))
    k2.metric("Scenario Score",f"{best['scenario_score']:.1f}")
    k3.metric("Travel Improvement",f"{best['travel_improvement_pct']:.2f}%")
    k4.metric("Peak Lane Change",f"{best['peak_lane_change_pct']:.2f}%")
    k5.metric("Inventory Moves",f"{int(best['slotting_moves']):,}")

    left,right=st.columns(2)

    with left:
        fig=px.bar(
            comp.sort_values("scenario_score",ascending=False),
            x="scenario_name",
            y="scenario_score",
            color="scenario_name",
            text="scenario_score",
            color_discrete_sequence=FIORI_PALETTE,
            title="Scenario Decision Score"
        )
        fig.update_traces(texttemplate="%{text:.1f}",textposition="outside")
        st.plotly_chart(_fig(fig,420),use_container_width=True)

    with right:
        fig=px.scatter(
            comp,
            x="peak_lane_change_pct",
            y="travel_improvement_pct",
            size=comp["slotting_moves"].fillna(0)+1,
            color="scenario_name",
            hover_name="scenario_name",
            hover_data=["scenario_events","slotting_moves","scenario_score"],
            color_discrete_sequence=FIORI_PALETTE,
            title="Travel Benefit vs Congestion Impact"
        )
        st.plotly_chart(_fig(fig,420),use_container_width=True)

    left,right=st.columns(2)

    with left:
        fig=px.bar(
            comp,
            x="scenario_name",
            y="average_distance_per_pick_ft",
            color="scenario_name",
            color_discrete_sequence=FIORI_PALETTE,
            title="Average Distance per Pick"
        )
        st.plotly_chart(_fig(fig,400),use_container_width=True)

    with right:
        fig=px.bar(
            comp,
            x="scenario_name",
            y="peak_lane_traversals_per_window",
            color="scenario_name",
            color_discrete_sequence=FIORI_PALETTE,
            title="Peak Lane Traversals / 15 min"
        )
        st.plotly_chart(_fig(fig,400),use_container_width=True)

    st.markdown("### Scenario Comparison")
    cols=[c for c in [
        "rank","scenario_name","demand_multiplier","slotting_moves","scenario_events",
        "changed_events","average_distance_per_pick_ft","picks_per_labor_hour",
        "peak_lane","peak_lane_traversals_per_window","travel_improvement_pct",
        "peak_lane_change_pct","move_penalty_pct","scenario_score"
    ] if c in comp.columns]
    st.dataframe(
        comp.sort_values("rank")[cols],
        use_container_width=True,
        hide_index=True,
    )

    st.markdown("### Score Weights")

    defaults={"travel":0.55,"congestion":0.35,"moves":0.10}
    if summary_path.exists():
        try:
            payload=json.loads(summary_path.read_text(encoding="utf-8"))
            defaults=payload.get("weights",defaults)
        except Exception:
            pass

    w1,w2,w3=st.columns(3)
    w1.metric("Travel Weight",f"{float(defaults.get('travel',0.55))*100:.0f}%")
    w2.metric("Congestion Weight",f"{float(defaults.get('congestion',0.35))*100:.0f}%")
    w3.metric("Move Effort Weight",f"{float(defaults.get('moves',0.10))*100:.0f}%")

    st.caption(
        "Weights are currently supplied to Step 38 at runtime. "
        "Next we can make these sliders and execute scenarios directly from the dashboard."
    )

    with st.expander("How to interpret Step 38"):
        st.markdown("""
A higher **Scenario Score** is better.

The current score starts at 50, then:

- **adds** weighted travel improvement,
- **subtracts** weighted peak-lane increase,
- **subtracts** inventory-move effort.

This is intentionally transparent and provisional. It is a decision-support score, not yet a full cost optimizer.

After physical calibration we should replace relative lane pressure with calibrated capacity/utilization and then add replenishment impact.
""")


