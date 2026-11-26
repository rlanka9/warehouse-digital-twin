from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import streamlit as st

def render_inventory_scenario(root:Path):
 st.markdown("## Inventory What-If Lab")
 st.caption("Virtually re-slot inventory, replay the same historical picks, and compare against baseline without changing SAP.")
 out=root/"results"/"scenario"
 summary=out/"scenario_summary.json";detail=out/"scenario_event_detail.csv";bymat=out/"scenario_by_material.csv"
 st.info("Scenario state is isolated from SAP/LQUA. Nothing on this page posts inventory changes.")
 if not summary.exists():
  st.markdown("### Create a scenario")
  st.code("material,source_bin,target_bin\nMATNR,W114909,W020312",language="text")
  st.write("Run Stage 34, then refresh this page.")
  return
 s=json.loads(summary.read_text(encoding="utf-8"))
 c1,c2,c3,c4,c5=st.columns(5)
 c1.metric("Moves",f"{s.get('scenario_moves',0):,}");c2.metric("Affected Picks",f"{s.get('affected_events',0):,}")
 c3.metric("Baseline Travel",f"{s.get('baseline_distance_ft',0):,.0f} ft")
 c4.metric("Scenario Travel",f"{s.get('scenario_distance_ft',0):,.0f} ft")
 c5.metric("Travel Improvement",f"{s.get('travel_improvement_pct',0):.2f}%")
 if bymat.exists():
  df=pd.read_csv(bymat)
  if len(df):
   st.markdown("### Benefit by Material")
   fig=px.bar(df.sort_values("distance_saving_ft",ascending=False).head(30),x="material",y="distance_saving_ft",hover_data=["affected_picks","improvement_pct"])
   st.plotly_chart(fig,use_container_width=True)
   st.dataframe(df.sort_values("distance_saving_ft",ascending=False),use_container_width=True,hide_index=True)
 if detail.exists():
  d=pd.read_csv(detail)
  if len(d):
   st.markdown("### Pick-Level Replay")
   st.dataframe(d[d["changed"]==True].sort_values("distance_saving_ft",ascending=False).head(200),use_container_width=True,hide_index=True)
 st.warning("Stage 34 V1 evaluates travel-distance impact. Replenishment, bin capacity, SKU dimensions and congestion deltas are deliberately not scored yet; those become constraints in Stages 35–37.")
