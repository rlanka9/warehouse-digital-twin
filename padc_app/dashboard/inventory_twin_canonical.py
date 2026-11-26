from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

from padc_app.dashboard.te_fiori_theme import page_title, FIORI_PALETTE
from padc_app.dashboard.dashboard_data_paths import canonical_root

@st.cache_data(show_spinner=False)
def _pq(path):
    return pd.read_parquet(path)

def render_inventory_twin_canonical(root:Path):
    page_title(
        "Inventory Twin",
        "Current inventory state from the canonical InventorySegment model.",
        "Canonical Inventory"
    )
    p=canonical_root(root)/"inventory"/"inventory_segment.parquet"
    if not p.exists():
        st.warning(f"Canonical inventory not found: {p}")
        return

    d=_pq(str(p))
    for c in ["material_id","batch_id","storage_type","storage_bin","storage_location","rotation_policy"]:
        if c in d: d[c]=d[c].fillna("").astype(str).str.strip()

    k1,k2,k3,k4,k5=st.columns(5)
    k1.metric("Inventory Segments",f"{len(d):,}")
    k2.metric("Materials",f"{d['material_id'].nunique():,}" if "material_id" in d else "-")
    k3.metric("Batches",f"{d.loc[d.get('batch_id','')!='','batch_id'].nunique():,}" if "batch_id" in d else "-")
    k4.metric("Storage Bins",f"{d['storage_bin'].nunique():,}" if "storage_bin" in d else "-")
    k5.metric("Storage Types",f"{d['storage_type'].nunique():,}" if "storage_type" in d else "-")

    a,b,c=st.columns(3)
    material=a.text_input("Material contains")
    types=sorted(x for x in d.get("storage_type",pd.Series(dtype=str)).dropna().astype(str).unique() if x)
    selected_types=b.multiselect("Storage Types",types)
    rotation_vals=sorted(x for x in d.get("rotation_policy",pd.Series(dtype=str)).dropna().astype(str).unique() if x)
    rotations=c.multiselect("Rotation Policy",rotation_vals)

    f=d.copy()
    if material and "material_id" in f:
        f=f[f["material_id"].str.contains(material,case=False,regex=False)]
    if selected_types and "storage_type" in f:
        f=f[f["storage_type"].isin(selected_types)]
    if rotations and "rotation_policy" in f:
        f=f[f["rotation_policy"].isin(rotations)]

    left,right=st.columns(2)
    with left:
        if "storage_type" in f:
            x=f["storage_type"].value_counts().rename_axis("Storage Type").reset_index(name="Segments")
            st.plotly_chart(px.bar(x,x="Storage Type",y="Segments",title="Inventory Segments by Storage Type",
                                   color_discrete_sequence=FIORI_PALETTE),use_container_width=True)
    with right:
        if "rotation_policy" in f:
            x=f["rotation_policy"].value_counts().rename_axis("Rotation").reset_index(name="Segments")
            st.plotly_chart(px.pie(x,names="Rotation",values="Segments",hole=.55,title="FIFO / FEFO Classification",
                                   color_discrete_sequence=FIORI_PALETTE),use_container_width=True)

    st.markdown("### Current Inventory Segments")
    preferred=[c for c in [
        "inventory_segment_id","material_id","batch_id","plant","storage_location",
        "storage_type","storage_bin","total_quantity","available_quantity","uom",
        "fifo_date","fefo_expiration_date","rotation_policy","storage_unit_id",
        "stock_category","putaway_block","stock_removal_block"
    ] if c in f.columns]
    st.dataframe(f[preferred].head(2000),use_container_width=True,hide_index=True,height=560)
