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
    fig.update_layout(template="plotly_white",paper_bgcolor="#fff",plot_bgcolor="#fff",
                      colorway=FIORI_PALETTE,margin=dict(l=20,r=20,t=45,b=25),height=height)
    return fig

def render_replenishment_what_if(root:Path):
    page_title(
        "Replenishment What-If",
        "Estimate whether travel savings from re-slotting are offset by additional replenishment work.",
        "Step 39"
    )

    out=root/"results"/"replenishment"
    comp=_read(out/"replenishment_scenario_comparison.csv")

    st.info(
        "Step 39 uses actual LTAP pick quantity when a supported quantity field is present; otherwise it falls back to 1 unit per pick event. "
        "The old source bin is currently treated as the reserve source and target capacity is configured by storage type."
    )

    if comp.empty:
        st.markdown("### Run Step 39")
        st.code(
            "python steps\\39_run_replenishment_what_if.py `\n"
            "  --ltap work\\PA2\\20260101_20260801\\raw\\LTAP_OUTBOUND_PICK.csv `\n"
            "  --lane-graph work\\PA2\\20260101_20260801\\lanes\\lane_network.graphml `\n"
            "  --bin-map work\\PA2\\20260101_20260801\\lanes\\lane_bin_map.csv `\n"
            "  --slotting-dir work\\PA2\\20260101_20260801\\results\\slotting_optimizer `\n"
            "  --config config\\replenishment_config.yaml `\n"
            "  --output-dir work\\PA2\\20260101_20260801\\results\\replenishment",
            language="powershell",
        )
        return

    for c in ["scenario_moves","affected_historical_picks","historical_demand_qty",
              "estimated_replenishments","estimated_replenishment_travel_ft",
              "estimated_replenishment_handling_seconds"]:
        if c in comp.columns:
            comp[c]=pd.to_numeric(comp[c],errors="coerce")

    best=comp.sort_values("estimated_replenishment_travel_ft").iloc[0]

    k1,k2,k3,k4,k5=st.columns(5)
    k1.metric("Scenario",str(best["scenario"]))
    k2.metric("Moves",f"{int(best['scenario_moves']):,}")
    k3.metric("Affected Picks",f"{int(best['affected_historical_picks']):,}")
    k4.metric("Est. Replenishments",f"{int(best['estimated_replenishments']):,}")
    k5.metric("Replenishment Travel",f"{float(best['estimated_replenishment_travel_ft']):,.0f} ft")

    left,right=st.columns(2)
    with left:
        fig=px.bar(
            comp,
            x="scenario",
            y="estimated_replenishments",
            color="scenario",
            color_discrete_sequence=FIORI_PALETTE,
            title="Estimated Replenishments by Scenario"
        )
        st.plotly_chart(_fig(fig,400),use_container_width=True)

    with right:
        fig=px.bar(
            comp,
            x="scenario",
            y="estimated_replenishment_travel_ft",
            color="scenario",
            color_discrete_sequence=FIORI_PALETTE,
            title="Estimated Replenishment Travel"
        )
        st.plotly_chart(_fig(fig,400),use_container_width=True)

    st.markdown("### Scenario Comparison")
    cols=[c for c in [
        "scenario","scenario_moves","affected_historical_picks","historical_demand_qty",
        "quantity_basis","estimated_replenishments","estimated_replenishment_travel_ft",
        "estimated_replenishment_handling_seconds"
    ] if c in comp.columns]
    st.dataframe(comp[cols],use_container_width=True,hide_index=True)

    st.markdown("### Current Capacity Assumptions")
    cap=pd.DataFrame([
        ["200",400],["210",400],["400",300],["410",250],
        ["500",800],["510",600],["520",500],["915",200],
    ],columns=["Storage Type","Assumed Capacity Units"])
    st.dataframe(cap,use_container_width=True,hide_index=True)

    with st.expander("Step 39 assumptions and limitations"):
        st.markdown("""
- Old source bin = provisional reserve source.
- New target bin = forward-pick face.
- Capacity is configured by storage type, not actual SKU/bin dimensions.
- Initial fill is treated as setup, not an operating replenishment.
- Replenishment travel uses graph distance × round-trip factor.
- No forklift availability, queueing, stockout timing or replenishment scheduling yet.

These assumptions should be replaced as we validate real bin capacity, packaging quantity and replenishment process.
""")
