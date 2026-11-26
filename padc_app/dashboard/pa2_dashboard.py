from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from padc_app.dashboard.warehouse_structured_heatmap import render_structured_rack_heatmap
from padc_app.dashboard.data_ingestion_view_v2 import render_data_ingestion_v2
from padc_app.dashboard.congestion_view_v2 import render_congestion_v2
from padc_app.dashboard.inventory_twin_canonical import render_inventory_twin_canonical
from padc_app.dashboard.inventory_what_if_view_v2 import render_inventory_what_if_v2
from padc_app.dashboard.slotting_optimizer_canonical_v2 import render_slotting_optimizer_canonical
from padc_app.dashboard.warehouse_graph_view import render_graph_view
from padc_app.dashboard.scenario_lab_view import render_scenario_lab
from padc_app.dashboard.operational_what_if_view import render_operational_what_if
from padc_app.dashboard.replenishment_what_if_view_v2 import render_replenishment_what_if_v2
from padc_app.dashboard.outbound_backbone_view import render_outbound_backbone
from padc_app.dashboard.inbound_backbone_view_v2 import render_inbound_backbone_v2
from padc_app.dashboard.production_profile_view import render_production_profile
from padc_app.dashboard.canonical_data_viewer import render_canonical_data_viewer
from padc_app.dashboard.dashboard_data_paths import production_root
from padc_app.dashboard.model_confidence_view_v2 import render_model_confidence_v2
from padc_app.dashboard.te_fiori_theme import apply_fiori_theme, render_topbar, render_contextbar, page_title, FIORI_PALETTE

st.set_page_config(page_title="TE Warehouse Digital Twin | PA2",page_icon="🏭",layout="wide",initial_sidebar_state="expanded")
apply_fiori_theme()
px.defaults.template="plotly_white"
px.defaults.color_discrete_sequence=FIORI_PALETTE

def read_json(path):
    p=Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

@st.cache_data(show_spinner=False)
def read_csv(path,dtype=None):
    return pd.read_csv(path,dtype=dtype)

def pct_delta(new,old):
    try:
        return 100*(float(new)-float(old))/float(old) if float(old)!=0 else None
    except: return None

DEFAULT_ROOT=Path("work/PA2/20260101_20260801")
with st.sidebar:
    st.markdown("### TE Warehouse Digital Twin")
    st.caption("PA2 · Warehouse Decision Support")
    root_text=st.text_input("Dataset Root",value=str(DEFAULT_ROOT))
    ROOT=Path(root_text)
    st.markdown("---")
    page=st.radio("Navigation",[
        "⌂  Home",
        "▤  Data Ingestion",
        "▧  Production Profile",
        "▥  Canonical Data Viewer",
        "⇢  Outbound Backbone",
        "⇠  Inbound Backbone",
        "◇  Inventory Twin",
        "⇄  Inventory What-If — Historical",
        "◎  Slotting Optimization",
        "▦  Warehouse Heatmap",
        "🕸  Warehouse Graph Model",
        "⬡  3D Warehouse Heatmap",
        "⑂  Picking Strategies",
        "△  Congestion",
        "⚗  Scenario Lab",
        "◉  Operational What-If",
        "↻  Replenishment What-If",
        "♢  Model Confidence"
    ],label_visibility="collapsed")
    st.markdown("---")
    st.caption("Historical replay and current canonical state are separate by design. Replenishment, congestion and remaining physical assumptions are pending warehouse calibration.")

PAGE_MAP={
    "⌂  Home":"Executive Overview",
    "▤  Data Ingestion":"Data Ingestion",
    "▧  Production Profile":"Production Profile",
    "▥  Canonical Data Viewer":"Canonical Data Viewer",
    "⇢  Outbound Backbone":"Outbound Backbone",
    "⇠  Inbound Backbone":"Inbound Backbone",
    "◇  Inventory Twin":"Inventory Twin",
    "⇄  Inventory What-If — Historical":"Inventory What-If — Historical",
    "◎  Slotting Optimization":"Slotting Optimization",
    "▦  Warehouse Heatmap":"Warehouse Heatmap",
    "🕸  Warehouse Graph Model":"Warehouse Graph Model",
    "⬡  3D Warehouse Heatmap":"3D Warehouse Heatmap",
    "⑂  Picking Strategies":"Picking Strategies",
    "△  Congestion":"Congestion",
    "⚗  Scenario Lab":"Scenario Lab",
    "◉  Operational What-If":"Operational What-If",
    "↻  Replenishment What-If":"Replenishment What-If",
    "♢  Model Confidence":"Model Confidence",
}
page=PAGE_MAP.get(page,page)

heatmap_dir=ROOT/"results"/"heatmap"
graph_dir=ROOT/"graph"
scenario_dir=ROOT/"results"/"scenarios"
congestion_dir=ROOT/"results"/"congestion"
picking_dir=ROOT/"results"/"picking_strategy"
PROD_ROOT=production_root(ROOT)
CANONICAL_ROOT=PROD_ROOT/"canonical"
PROD_RESULTS=PROD_ROOT/"results"

baseline=read_json(ROOT/"results"/"baseline_graph.json")
slotting=read_json(ROOT/"results"/"slotting_scenario.json")
slot_plan=read_json(ROOT/"results"/"slotting_plan.json")

render_topbar("Warehouse Digital Twin","SAP WM · PA2 Distribution Center · Optimization & Simulation")
render_contextbar()

if page=="Data Ingestion":
    render_data_ingestion_v2(ROOT)

elif page=="Production Profile":
    render_production_profile(ROOT)

elif page=="Canonical Data Viewer":
    render_canonical_data_viewer(ROOT)

elif page=="Outbound Backbone":
    render_outbound_backbone(ROOT)

elif page=="Inbound Backbone":
    render_inbound_backbone_v2(ROOT)

elif page=="Inventory Twin":
    render_inventory_twin_canonical(ROOT)

elif page=="Inventory What-If — Historical":
    render_inventory_what_if_v2(ROOT)

elif page=="Slotting Optimization":
    render_slotting_optimizer_canonical(ROOT)

elif page=="Executive Overview":
    page_title(
        "Warehouse Digital Twin",
        "Historical replay + canonical production state + constraint-aware optimization.",
        "PA2 Decision Support",
    )

    base_distance=baseline.get("total_distance_ft",slotting.get("baseline_total_distance_ft",0))
    opt_distance=slotting.get("scenario_total_distance_ft",base_distance)
    base_pph=baseline.get("picks_per_labor_hour",slotting.get("baseline_picks_per_labor_hour",0))
    opt_pph=slotting.get("scenario_picks_per_labor_hour",base_pph)
    picks=baseline.get("pick_event_count",baseline.get("event_count",slotting.get("event_count",0)))
    inv_path=CANONICAL_ROOT/"inventory"/"inventory_segment.parquet"
    unified_summary=read_json(PROD_RESULTS/"unified_slotting_v2"/"step48_summary.json")
    canonical_inventory_rows=0
    canonical_materials=0
    if inv_path.exists():
        try:
            inv_kpi=pd.read_parquet(inv_path,columns=["material_id"])
            canonical_inventory_rows=len(inv_kpi)
            canonical_materials=inv_kpi["material_id"].nunique()
        except Exception:
            pass

    c1,c2,c3,c4,c5=st.columns(5)
    c1.metric("Historical Picks",f"{int(picks):,}" if picks else "-")
    c2.metric("Current Inventory Segments",f"{canonical_inventory_rows:,}" if canonical_inventory_rows else "-")
    c3.metric("Current Materials",f"{canonical_materials:,}" if canonical_materials else "-")
    c4.metric("Strategic Slotting Opportunities",
              f"{unified_summary.get('strategic_recommendation_rows',0):,}"
              if unified_summary else "-")
    c5.metric("Execution Ready",
              f"{unified_summary.get('execution_ready_rows',0):,}"
              if unified_summary else "-")

    st.markdown("### Model Layers")
    l1,l2,l3,l4=st.columns(4)
    l1.info("**Historical Replay**\n\nLTAP/LTAK + route graph")
    l2.info("**Canonical State**\n\nOrders · Tasks · Inventory · Materials")
    l3.info("**Constraint Layer**\n\nFIFO/FEFO · material/storage rules")
    l4.info("**Optimization**\n\nStrategic recommendation + execution readiness")


    st.markdown("### Data Foundation Status")
    foundation_rows=[
        ("Historical replay", ROOT/"results"/"baseline_graph.json"),
        ("Canonical inventory", CANONICAL_ROOT/"inventory"/"inventory_segment.parquet"),
        ("Goods movement events", CANONICAL_ROOT/"gr"/"goods_movement_events.parquet"),
        ("Inbound GR/task linkage", CANONICAL_ROOT/"inbound_linkage_v2"/"gr_to_warehouse_task_bridge.parquet"),
        ("Constraint assessment", PROD_RESULTS/"constraint_slotting"/"current_inventory_constraint_assessment.parquet"),
        ("Unified slotting", PROD_RESULTS/"unified_slotting_v2"/"unified_slotting_ranking.parquet"),
    ]
    foundation=pd.DataFrame([
        {"Layer":name,"Status":"Available" if path.exists() else "Not built","Path":str(path)}
        for name,path in foundation_rows
    ])
    st.dataframe(foundation,use_container_width=True,hide_index=True)

    st.markdown("### Baseline vs Optimized")
    frame=pd.DataFrame([
        {"Metric":"Travel Distance (kft)","Baseline":base_distance/1000 if base_distance else 0,"Optimized":opt_distance/1000 if opt_distance else 0},
        {"Metric":"Picks / Labor Hour","Baseline":base_pph,"Optimized":opt_pph},
    ])
    fig=go.Figure()
    fig.add_bar(x=frame["Metric"],y=frame["Baseline"],name="Baseline")
    fig.add_bar(x=frame["Metric"],y=frame["Optimized"],name="Optimized")
    fig.update_layout(barmode="group",height=380,legend_orientation="h",margin=dict(l=20,r=20,t=30,b=20))
    st.plotly_chart(fig,use_container_width=True)

    left,right=st.columns(2)
    with left:
        st.markdown("### Travel Burden by Zone")
        p=heatmap_dir/"travel_by_zone.csv"
        if p.exists():
            df=read_csv(str(p))
            st.plotly_chart(px.bar(df,x="zone",y="travel_burden_ft",hover_data=df.columns),use_container_width=True)
        else: st.info("Run Stage 14 to populate zone analytics.")
    with right:
        st.markdown("### Top Material Opportunities")
        p=heatmap_dir/"travel_by_material.csv"
        if p.exists():
            df=read_csv(str(p),dtype={"material":str}).head(12)
            st.plotly_chart(px.bar(df.iloc[::-1],x="travel_burden_ft",y="material",orientation="h",hover_data=df.columns),use_container_width=True)
        else: st.info("Run Stage 14 to populate material analytics.")

elif page=="Warehouse Heatmap":
    st.markdown("## Interactive Warehouse Heatmap")
    bins_path=graph_dir/"parsed_bins.csv"; travel_path=heatmap_dir/"travel_by_bin.csv"
    if not bins_path.exists() or not travel_path.exists():
        st.warning("parsed_bins.csv and Stage 14 travel_by_bin.csv are required."); st.stop()
    bins=read_csv(str(bins_path),dtype={"storage_type":str,"storage_bin":str,"zone":str})
    travel=read_csv(str(travel_path),dtype={"storage_type":str,"storage_bin":str,"zone":str})
    df=bins.merge(travel[["storage_type","storage_bin","pick_count","route_distance_ft","travel_burden_ft"]],on=["storage_type","storage_bin"],how="left")
    for c in ["pick_count","route_distance_ft","travel_burden_ft"]:
        df[c]=pd.to_numeric(df[c],errors="coerce").fillna(0)
    a,b,c,d=st.columns([1.2,1.2,1.5,1])
    metric=a.selectbox("Heat metric",["travel_burden_ft","pick_count","route_distance_ft"],format_func=lambda x:{"travel_burden_ft":"Travel Burden","pick_count":"Pick Frequency","route_distance_ft":"Route Distance"}[x])
    zones=sorted(df["zone"].dropna().astype(str).unique()); selected_zones=b.multiselect("Zones",zones,default=zones)
    types=sorted(df["storage_type"].dropna().astype(str).unique()); selected_types=c.multiselect("Storage Types",types,default=types)
    active=d.toggle("Picked bins only",True)
    f=df[df["zone"].astype(str).isin(selected_zones)&df["storage_type"].astype(str).isin(selected_types)].copy()
    if active:f=f[f["pick_count"]>0]
    fig=px.scatter(f,x="x",y="y",color=metric,size="pick_count",size_max=22,hover_name="storage_bin",
                   hover_data={"storage_type":True,"zone":True,"pick_count":":,.0f","route_distance_ft":":,.1f","travel_burden_ft":":,.1f","x":":,.1f","y":":,.1f"},
                   color_continuous_scale="Turbo",title="PA2 Spatial Pick / Travel Heatmap")
    fig.update_yaxes(scaleanchor="x",scaleratio=1);fig.update_layout(height=720,margin=dict(l=20,r=20,t=55,b=20))
    st.plotly_chart(fig,use_container_width=True)
    st.dataframe(f.sort_values("travel_burden_ft",ascending=False)[["storage_type","storage_bin","zone","pick_count","route_distance_ft","travel_burden_ft"]].head(30),use_container_width=True,hide_index=True)

elif page=="Warehouse Graph Model":
    render_graph_view(ROOT)

elif page=="3D Warehouse Heatmap":
    st.markdown("## 3D Warehouse Heatmap")
    st.caption(
        "Rack-level activity visualization using the confirmed PA2 bin structure: Zone / Aisle / Side / Column / Row."
    )

    bins_path=graph_dir/"parsed_bins.csv"
    travel_path=heatmap_dir/"travel_by_bin.csv"

    if not bins_path.exists() or not travel_path.exists():
        st.warning(
            "This view requires graph/parsed_bins.csv and "
            "results/heatmap/travel_by_bin.csv."
        )
        st.stop()

    bins=read_csv(
        str(bins_path),
        dtype={"storage_type":str,"storage_bin":str,"zone":str},
    )
    travel=read_csv(
        str(travel_path),
        dtype={"storage_type":str,"storage_bin":str,"zone":str},
    )

    active_heat=render_structured_rack_heatmap(
        bins,
        travel,
        baseline=baseline,
        slotting=slotting,
        key_prefix="pa2_physical",
    )

    st.markdown("### Operational Analytics")
    ch1,ch2,ch3,ch4=st.columns(4)

    with ch1:
        st.markdown("#### Travel Burden by Zone")
        p=heatmap_dir/"travel_by_zone.csv"
        if p.exists():
            df=read_csv(str(p))
            fig=px.pie(
                df,
                values="travel_burden_ft",
                names="zone",
                hole=.62,
            )
            fig.update_layout(
                height=300,
                margin=dict(l=10,r=10,t=10,b=10),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                font=dict(color="#223548"),
                showlegend=True,
            )
            st.plotly_chart(fig,use_container_width=True)
        else:
            st.info("Stage 14 output not found.")

    with ch2:
        st.markdown("#### Top 10 Bins")
        if travel_path.exists():
            df=read_csv(
                str(travel_path),
                dtype={"storage_type":str,"storage_bin":str,"zone":str},
            ).sort_values(
                "travel_burden_ft",
                ascending=False,
            ).head(10)
            fig=px.bar(
                df.iloc[::-1],
                x="travel_burden_ft",
                y="storage_bin",
                orientation="h",
            )
            fig.update_layout(
                height=300,
                margin=dict(l=5,r=5,t=10,b=10),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                font=dict(color="#223548"),
                showlegend=False,
            )
            st.plotly_chart(fig,use_container_width=True)

    with ch3:
        st.markdown("#### Picks by Hour")
        p=congestion_dir/"congestion_by_hour.csv"
        if p.exists():
            df=read_csv(str(p))
            fig=px.bar(
                df,
                x="hour",
                y="pick_events",
            )
            fig.update_layout(
                height=300,
                margin=dict(l=5,r=5,t=10,b=10),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                font=dict(color="#223548"),
                showlegend=False,
            )
            st.plotly_chart(fig,use_container_width=True)
        else:
            st.info("Run Stage 21 for hourly activity.")

    with ch4:
        st.markdown("#### Storage Type Distribution")
        if active_heat is not None and len(active_heat):
            dist=(
                active_heat.groupby("storage_type",as_index=False)
                .agg(picks=("pick_count","sum"))
                .sort_values("picks",ascending=False)
            )
            fig=px.pie(
                dist,
                values="picks",
                names="storage_type",
                hole=.62,
            )
            fig.update_layout(
                height=300,
                margin=dict(l=10,r=10,t=10,b=10),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                font=dict(color="#223548"),
            )
            st.plotly_chart(fig,use_container_width=True)

    st.markdown("---")
    f1,f2,f3=st.columns([1.3,1.1,2.5])

    with f1:
        st.markdown("#### About This Model")
        st.caption(
            "SAP WM LTAP/LTAK history drives activity. "
            "The E/W/P/R display layout follows the supplied PA2 floor plan. "
            "Fine physical measurements remain pending warehouse validation."
        )

    with f2:
        st.markdown("#### Confidence Level")
        st.progress(0.68,text="Medium — 68%")
        st.caption(
            "SAP activity is actual; physical distances and bin geometry "
            "still contain inferred/assumed values."
        )

    with f3:
        st.markdown("#### Key Insights")
        if (heatmap_dir/"travel_by_zone.csv").exists():
            z=read_csv(str(heatmap_dir/"travel_by_zone.csv"))
            if len(z):
                best=z.sort_values("travel_burden_ft",ascending=False).iloc[0]
                total=z["travel_burden_ft"].sum()
                share=100*best["travel_burden_ft"]/total if total else 0
                st.write(
                    f"• **{best['zone']}** currently drives the highest modeled "
                    f"travel burden ({share:.1f}% of zone burden)."
                )
        if slotting:
            st.write(
                f"• Current slotting scenario indicates "
                f"**{slotting.get('gross_distance_reduction_pct',0):.2f}%** "
                "modeled travel reduction."
            )
        st.write(
            "• Use the warehouse visit to validate aisle spacing, shipping anchor, "
            "bin numbering, and actual picker trip behavior."
        )

elif page=="Congestion":
    render_congestion_v2(congestion_dir)

elif page=="Scenario Lab":
    render_scenario_lab(ROOT)

elif page=="Operational What-If":
    render_operational_what_if(ROOT)

elif page=="Replenishment What-If":
    render_replenishment_what_if_v2(ROOT)

elif page=="Model Confidence":
    render_model_confidence_v2(ROOT)
