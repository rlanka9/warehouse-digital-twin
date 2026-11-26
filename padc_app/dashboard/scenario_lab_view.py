from pathlib import Path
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

def _fig(fig,height=None):
    fig.update_layout(template="plotly_white",paper_bgcolor="#FFFFFF",plot_bgcolor="#FFFFFF",
                      colorway=FIORI_PALETTE,margin=dict(l=20,r=20,t=45,b=25))
    if height: fig.update_layout(height=height)
    return fig

def render_scenario_lab(root:Path):
    page_title(
        "What-If Scenario Lab",
        "Compare baseline PA2 performance with demand-growth scenarios while keeping current physical assumptions explicit.",
        "Simulation"
    )

    out=root/"results"/"what_if"
    comp_path=out/"demand_scenario_comparison.csv"
    comp=_read(comp_path)

    st.info(
        "Current demand scenarios use historical PA2 picks as the observed demand mix. "
        "Incremental volume is bootstrap-sampled from the same history. Physical routing remains "
        "provisional until the Sep 3 warehouse validation."
    )

    if comp.empty:
        st.markdown("### Run the first scenario set")
        st.code(
            "python steps\\37b_compare_demand_scenarios.py `\n"
            "  --ltap work\\PA2\\20260101_20260801\\raw\\LTAP_OUTBOUND_PICK.csv `\n"
            "  --lane-graph work\\PA2\\20260101_20260801\\lanes\\lane_network.graphml `\n"
            "  --bin-map work\\PA2\\20260101_20260801\\lanes\\lane_bin_map.csv `\n"
            "  --output-dir work\\PA2\\20260101_20260801\\results\\what_if",
            language="powershell",
        )
        return

    numeric=[
        "demand_multiplier","baseline_events","scenario_events","routed_events","unrouted_events",
        "total_distance_ft","average_distance_per_pick_ft","total_work_seconds",
        "picks_per_labor_hour","peak_lane_traversals_per_window","distance_delta_pct","peak_lane_delta_pct"
    ]
    for c in numeric:
        if c in comp.columns:
            comp[c]=pd.to_numeric(comp[c],errors="coerce")

    base=comp.loc[comp["scenario_name"]=="Baseline"].iloc[0] if (comp["scenario_name"]=="Baseline").any() else comp.iloc[0]
    max_row=comp.sort_values("demand_multiplier").iloc[-1]

    c1,c2,c3,c4,c5=st.columns(5)
    c1.metric("Baseline Picks",f"{int(base['scenario_events']):,}")
    c2.metric("Baseline Travel",f"{base['total_distance_ft']/1000:,.1f}k ft")
    c3.metric("Baseline Avg / Pick",f"{base['average_distance_per_pick_ft']:,.0f} ft")
    c4.metric("Baseline Picks / Labor Hr",f"{base['picks_per_labor_hour']:,.2f}")
    c5.metric("Highest Scenario",str(max_row["scenario_name"]))

    st.markdown("### Demand Growth Comparison")

    left,right=st.columns(2)
    with left:
        fig=px.bar(
            comp,
            x="scenario_name",
            y="scenario_events",
            text="scenario_events",
            color="scenario_name",
            color_discrete_sequence=FIORI_PALETTE,
            title="Pick Volume"
        )
        fig.update_traces(texttemplate="%{text:,.0f}",textposition="outside")
        st.plotly_chart(_fig(fig,390),use_container_width=True)

    with right:
        fig=px.line(
            comp,
            x="scenario_name",
            y="total_distance_ft",
            markers=True,
            title="Modeled Travel vs Demand"
        )
        st.plotly_chart(_fig(fig,390),use_container_width=True)

    left,right=st.columns(2)
    with left:
        fig=px.line(
            comp,
            x="scenario_name",
            y="peak_lane_traversals_per_window",
            markers=True,
            title="Peak Lane Traversals per 15-Minute Window"
        )
        st.plotly_chart(_fig(fig,390),use_container_width=True)

    with right:
        fig=px.bar(
            comp,
            x="scenario_name",
            y="peak_lane_delta_pct",
            text="peak_lane_delta_pct",
            color="scenario_name",
            color_discrete_sequence=FIORI_PALETTE,
            title="Peak Lane Pressure Change vs Baseline"
        )
        fig.update_traces(texttemplate="%{text:.1f}%",textposition="outside")
        st.plotly_chart(_fig(fig,390),use_container_width=True)

    st.markdown("### Scenario KPI Comparison")
    cols=[c for c in [
        "scenario_name","demand_multiplier","scenario_events","routed_events","unrouted_events",
        "total_distance_ft","average_distance_per_pick_ft","picks_per_labor_hour",
        "peak_lane","peak_lane_traversals_per_window","distance_delta_pct","peak_lane_delta_pct"
    ] if c in comp.columns]
    st.dataframe(comp[cols],use_container_width=True,hide_index=True)

    st.markdown("### Scenario Assumptions")
    assumptions=pd.DataFrame([
        ["Demand mix","Historical LTAP pick/material/bin mix","Observed SAP history"],
        ["Incremental demand","Bootstrap sample from historical picks","Scenario assumption"],
        ["Routing","Current lane graph","Assumed physical topology"],
        ["Pick/Pack destination","Current PACK::PA2 graph endpoint","To be recalibrated"],
        ["Pack stations","5 assumed stations","Validate Sep 3"],
        ["Cross-aisles / exits","Current provisional graph","Validate Sep 3"],
        ["Lane capacity","Not calibrated","Traffic pressure only"],
        ["Walking speed","4.0 ft/sec","Model assumption"],
        ["Pick handling","12 sec","Model assumption"],
        ["Confirmation","4 sec","Model assumption"],
        ["Labor scaling","Not resource-constrained in Step 37","Future Step 40"],
        ["Replenishment","Not modeled yet","Future Step 39"],
    ],columns=["Model Element","Current Setting","Status"])
    st.dataframe(assumptions,use_container_width=True,hide_index=True)

    with st.expander("What Step 37 does — and does not — mean"):
        st.markdown("""
**It does:** preserve the historical material/bin mix, increase or reduce workload volume,
route the resulting picks through the same graph, and measure travel and lane-traffic changes.

**It does not yet:** simulate queueing, picker contention, pack-station capacity, replenishment,
forklift interaction or service-level failure.

That distinction is intentional. Those become additional scenario engines rather than being
silently approximated in the demand model.
""")
