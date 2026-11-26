from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import streamlit as st

from padc_app.dashboard.te_fiori_theme import page_title, FIORI_PALETTE
from padc_app.dashboard.dashboard_data_paths import production_results_root

@st.cache_data(show_spinner=False)
def _pq(path):
    return pd.read_parquet(path)

def render_slotting_optimizer_canonical(root:Path):
    page_title(
        "Constraint-Aware Slotting",
        "Strategic opportunity ranking with canonical constraints and current execution readiness.",
        "Canonical Optimization"
    )
    rroot=production_results_root(root)
    p=rroot/"unified_slotting_v2"/"unified_slotting_ranking.parquet"
    csv=rroot/"unified_slotting_v2"/"unified_slotting_ranking.csv"
    summary_path=rroot/"unified_slotting_v2"/"step48_summary.json"

    if p.exists():
        d=_pq(str(p))
    elif csv.exists():
        d=pd.read_csv(csv,low_memory=False)
    else:
        st.warning("Unified Step 48 v2 results are not available yet.")
        st.code(
            "python steps\\48_run_unified_slotting_scoring_v2.py `\n"
            "  --ranking work\\PA2\\20260101_20260801\\results\\slotting_optimizer\\slotting_opportunity_ranking.csv `\n"
            "  --inventory-dir work\\PA2\\production\\canonical\\inventory `\n"
            "  --output-dir work\\PA2\\production\\results\\unified_slotting_v2",
            language="powershell"
        )
        return

    summary=json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    st.markdown("### Optimization Status")
    status = pd.DataFrame([
        ["Travel", "ACTIVE", "Historical route/replay evidence"],
        ["Canonical constraints", "ACTIVE", "Inventory/material/storage rules"],
        ["FIFO / FEFO", "ACTIVE", "Current quant rotation classification"],
        ["Replenishment", "PENDING VALIDATION", "Warehouse visit: timing, trigger, UOM, min/max"],
        ["Congestion", "PENDING VALIDATION", "Warehouse visit: queues, hot spots, practical capacity"],
    ], columns=["Factor","Status","Basis / Next Validation"])
    st.dataframe(status,use_container_width=True,hide_index=True)

    k1,k2,k3,k4,k5=st.columns(5)
    k1.metric("Strategic Opportunities",f"{summary.get('strategic_recommendation_rows',len(d)):,}")
    k2.metric("Execution Ready",f"{summary.get('execution_ready_rows',0):,}")
    k3.metric("Source Lookup Needed",f"{summary.get('execution_requires_source_lookup_rows',0):,}")
    k4.metric("Hard Rejects",f"{summary.get('rejected_rows',0):,}")
    k5.metric("Scoring", "Travel only" if summary.get("score_weights_used",{}).get("travel")==1.0 else "Multi-factor")

    status_vals=sorted(d["execution_status"].dropna().astype(str).unique()) if "execution_status" in d else []
    conf_vals=sorted(d["constraint_confidence"].dropna().astype(str).unique()) if "constraint_confidence" in d else []
    a,b,c=st.columns(3)
    statuses=a.multiselect("Execution Status",status_vals)
    confidence=b.multiselect("Constraint Confidence",conf_vals)
    topn=c.selectbox("Show top", [10,25,50,100,318], index=2)

    f=d.copy()
    if statuses: f=f[f["execution_status"].isin(statuses)]
    if confidence: f=f[f["constraint_confidence"].isin(confidence)]
    rank_col="final_rank" if "final_rank" in f else "rank"
    if rank_col in f:
        f=f.sort_values(rank_col,na_position="last")

    left,right=st.columns([1.2,1])
    with left:
        if {"potential_distance_saving_ft","material_id"}.issubset(f.columns):
            x=f.head(topn)
            st.plotly_chart(px.bar(
                x.iloc[::-1],x="potential_distance_saving_ft",y="material_id",
                orientation="h",title=f"Top {min(topn,len(x))} Strategic Travel Opportunities",
                color_discrete_sequence=FIORI_PALETTE
            ),use_container_width=True)
    with right:
        if "constraint_confidence" in f:
            x=f["constraint_confidence"].value_counts().rename_axis("Confidence").reset_index(name="Opportunities")
            st.plotly_chart(px.pie(x,names="Confidence",values="Opportunities",hole=.55,
                                   title="Constraint Evidence",color_discrete_sequence=FIORI_PALETTE),use_container_width=True)

    st.markdown("### Unified Ranking")
    preferred=[c for c in [
        "final_rank","material_id","source_bin","target_bin","source_storage_type",
        "target_storage_type","potential_distance_saving_ft","constraint_confidence",
        "rotation_class","recommendation_status","execution_status","final_score"
    ] if c in f.columns]
    st.dataframe(f[preferred].head(topn),use_container_width=True,hide_index=True,height=560)

    if summary.get("optional_inputs",{}).get("replenishment_used") is False:
        st.info("Replenishment remains intentionally unweighted until warehouse operating practice is validated.")
