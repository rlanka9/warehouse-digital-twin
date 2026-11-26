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


def render_outbound_backbone(root: Path):
    page_title(
        "Outbound Backbone",
        "Trace production outbound deliveries into warehouse execution and picking activity.",
        "Production Process Backbone",
    )

    prod = production_root(root)
    delivery_path = prod / "staging" / "OUTBOUND_DELIVERY.parquet"
    ltap_path = prod / "staging" / "LTAP.parquet"

    if not delivery_path.exists():
        st.warning(f"Outbound delivery staging data not found: {delivery_path}")
        return

    delivery = _pq(str(delivery_path))
    ltap = _pq(str(ltap_path)) if ltap_path.exists() else pd.DataFrame()

    vbeln = _first(delivery, ["VBELN", "Delivery", "delivery"])
    posnr = _first(delivery, ["POSNR", "Item", "delivery_item"])
    matnr = _first(delivery, ["MATNR", "Material", "material"])
    qty = _first(delivery, ["LFIMG", "Delivery quantity", "delivery_qty"])
    actual = _first(delivery, ["LGMNG", "Actual quantity", "actual_qty"])
    dlvty = _first(delivery, ["LFART", "DlvTy", "delivery_type"])
    gi = _first(delivery, ["WADAT_IST", "Ac.GI date", "actual_gi_date", "Pl.GI date"])

    for c in [vbeln, posnr, matnr, dlvty]:
        if c: delivery[c] = _clean(delivery[c])

    order_count = delivery[vbeln].nunique() if vbeln else 0
    item_count = len(delivery)
    mat_count = delivery[matnr].nunique() if matnr else 0

    # LTAP task population: outbound picks are destination shipping areas / movement 601
    task_count = 0
    confirmed = 0
    if not ltap.empty:
        src_type = _first(ltap, ["VLTYP", "source_storage_type"])
        dst_type = _first(ltap, ["NLTYP", "destination_storage_type"])
        bwlvs = _first(ltap, ["BWLVS", "movement_type"])
        pquit = _first(ltap, ["PQUIT", "confirmed"])
        tanum = _first(ltap, ["TANUM", "transfer_order"])
        tapos = _first(ltap, ["TAPOS", "item"])

        mask = pd.Series(True, index=ltap.index)
        criteria = pd.Series(False, index=ltap.index)
        if bwlvs:
            criteria |= _clean(ltap[bwlvs]).isin(["601"])
        if dst_type:
            criteria |= _clean(ltap[dst_type]).isin(["910","911","912","913","914","916"])
        if criteria.any():
            mask = criteria
        ol = ltap[mask].copy()
        task_count = len(ol)
        if pquit:
            confirmed = int((~_clean(ol[pquit]).isin(["", "0", "N", "FALSE"])).sum())

    k1,k2,k3,k4,k5 = st.columns(5)
    k1.metric("Outbound Orders", f"{order_count:,}")
    k2.metric("Delivery Items", f"{item_count:,}")
    k3.metric("Materials", f"{mat_count:,}")
    k4.metric("Outbound Warehouse Tasks", f"{task_count:,}")
    k5.metric("Confirmed Tasks", f"{confirmed:,}")

    st.markdown("### Canonical Process Spine")
    st.markdown(
        "**OutboundOrder → WarehouseOrder → WarehouseTask → Movement → InventoryEvent**  \n"
        "The business-order count is sourced from production `OUTBOUND_DELIVERY`; "
        "warehouse execution is sourced from LTAP rather than synthesizing orders from tasks."
    )

    left, right = st.columns(2)
    with left:
        if dlvty:
            x = delivery[dlvty].replace("", "Blank").value_counts().rename_axis("Delivery Type").reset_index(name="Orders / Items")
            st.plotly_chart(
                px.bar(x, x="Delivery Type", y="Orders / Items", title="Outbound Delivery Types",
                       color_discrete_sequence=FIORI_PALETTE),
                use_container_width=True,
            )
    with right:
        if gi:
            dt = pd.to_datetime(delivery[gi], errors="coerce")
            x = dt.dropna().dt.date.value_counts().sort_index().rename_axis("Date").reset_index(name="Items")
            if not x.empty:
                st.plotly_chart(
                    px.line(x, x="Date", y="Items", markers=True, title="Outbound Items by GI Date",
                            color_discrete_sequence=FIORI_PALETTE),
                    use_container_width=True,
                )

    st.markdown("### Outbound Orders / Deliveries")
    preferred = [c for c in [vbeln, posnr, dlvty, gi, matnr, qty, actual] if c]
    st.dataframe(delivery[preferred].head(3000), use_container_width=True, hide_index=True, height=520)

    st.info(
        "Current production view uses outbound delivery as the business-order layer. "
        "A later canonical build can persist explicit OutboundOrder objects, but the UI no longer reports zero simply because LTAP lacks a business-document reference."
    )
