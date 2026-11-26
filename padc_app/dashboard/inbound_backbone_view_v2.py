from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

from padc_app.dashboard.te_fiori_theme import page_title, FIORI_PALETTE
from padc_app.dashboard.dashboard_data_paths import production_root


@st.cache_data(show_spinner=False)
def _pq(path):
    return pd.read_parquet(path)


def _clean(s):
    return s.fillna("").astype(str).str.strip()


def _first(df, names):
    return next((c for c in names if c in df.columns), None)


def render_inbound_backbone_v2(root: Path):
    page_title(
        "Inbound Backbone",
        "Trace production inbound deliveries through goods receipt into putaway execution.",
        "Production Process Backbone",
    )

    prod = production_root(root)
    delivery_path = prod / "staging" / "INBOUND_DELIVERY.parquet"
    gr_path = prod / "canonical" / "gr" / "goods_movement_events.parquet"
    process_path = prod / "canonical" / "inbound_linkage_v2" / "inbound_gr_process.parquet"
    bridge_path = prod / "canonical" / "inbound_linkage_v2" / "gr_to_warehouse_task_bridge.parquet"

    if not delivery_path.exists():
        st.warning(f"Inbound delivery staging data not found: {delivery_path}")
        return

    delivery = _pq(str(delivery_path))
    gr = _pq(str(gr_path)) if gr_path.exists() else pd.DataFrame()
    process = _pq(str(process_path)) if process_path.exists() else pd.DataFrame()
    bridge = _pq(str(bridge_path)) if bridge_path.exists() else pd.DataFrame()

    vbeln = _first(delivery, ["VBELN", "Delivery", "delivery"])
    matnr = _first(delivery, ["MATNR", "Material", "material"])
    plant = _first(delivery, ["WERKS", "Plnt", "plant"])
    sloc = _first(delivery, ["LGORT", "SLoc", "storage_location"])
    dlvty = _first(delivery, ["LFART", "DlvTy", "delivery_type"])
    qty = _first(delivery, ["LFIMG", "Delivery quantity", "delivery_qty"])

    for c in [vbeln, matnr, plant, sloc, dlvty]:
        if c: delivery[c] = _clean(delivery[c])

    order_count = delivery[vbeln].nunique() if vbeln else 0
    item_count = len(delivery)
    mat_count = delivery[matnr].nunique() if matnr else 0

    gr_count = len(gr)
    task_links = len(bridge)

    # Count distinct warehouse tasks when fields are present.
    warehouse_tasks = 0
    if not bridge.empty:
        to_col = _first(bridge, ["transfer_order", "TANUM", "warehouse_order_id"])
        item_col = _first(bridge, ["transfer_order_item", "TAPOS", "task_id"])
        if to_col and item_col:
            warehouse_tasks = bridge[[to_col, item_col]].astype(str).drop_duplicates().shape[0]
        else:
            warehouse_tasks = len(bridge)

    k1,k2,k3,k4,k5 = st.columns(5)
    k1.metric("Inbound Orders", f"{order_count:,}")
    k2.metric("Inbound Items", f"{item_count:,}")
    k3.metric("Goods Receipt Events", f"{gr_count:,}")
    k4.metric("Linked Putaway Tasks", f"{warehouse_tasks:,}")
    k5.metric("Materials", f"{mat_count:,}")

    st.markdown("### Canonical Process Spine")
    st.markdown(
        "**InboundOrder → GoodsReceipt → WarehouseOrder / WarehouseTask → InventorySegment**  \n"
        "Inbound orders come from production `INBOUND_DELIVERY`; GR comes from canonical MKPF/MSEG events; "
        "putaway linkage comes from the GR ↔ LTAP bridge."
    )

    if not process.empty:
        left, right = st.columns(2)
        with left:
            method = _first(process, ["inbound_link_method"])
            if method:
                x = process[method].fillna("").astype(str).replace("", "Unmatched").value_counts().rename_axis("Link Method").reset_index(name="GR Events")
                st.plotly_chart(
                    px.bar(x, x="Link Method", y="GR Events", title="Inbound ↔ GR Link Method",
                           color_discrete_sequence=FIORI_PALETTE),
                    use_container_width=True,
                )
        with right:
            conf = _first(process, ["inbound_link_confidence"])
            if conf:
                x = process[conf].fillna("").astype(str).replace("", "Unknown").value_counts().rename_axis("Confidence").reset_index(name="GR Events")
                st.plotly_chart(
                    px.pie(x, names="Confidence", values="GR Events", hole=.55, title="Inbound Link Confidence",
                           color_discrete_sequence=FIORI_PALETTE),
                    use_container_width=True,
                )

    st.markdown("### Inbound Orders / Deliveries")
    preferred = [c for c in [vbeln, dlvty, matnr, plant, sloc, qty] if c]
    st.dataframe(delivery[preferred].head(3000), use_container_width=True, hide_index=True, height=440)

    if not process.empty:
        with st.expander("Inbound → GR linkage detail"):
            st.dataframe(process.head(3000), use_container_width=True, hide_index=True, height=500)

    if not bridge.empty:
        with st.expander("GR → Warehouse Task bridge"):
            st.dataframe(bridge.head(3000), use_container_width=True, hide_index=True, height=500)

    st.info(
        "This view no longer derives InboundOrder counts from LTAP. Production inbound deliveries are the business-document truth; LTAP is used only for warehouse execution linkage."
    )
