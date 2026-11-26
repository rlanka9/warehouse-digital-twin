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

def render_inbound_backbone(root:Path):
    page_title(
        "Inbound Process Backbone",
        "Trace receiving and putaway work through the canonical warehouse process model.",
        "Step 42"
    )

    out=root/"canonical"/"inbound"
    summary_path=out/"inbound_process_backbone_summary.json"
    tasks=_read(out/"inbound_process_tasks.csv")
    orders=_read(out/"inbound_process_warehouse_orders.csv")

    if not summary_path.exists():
        st.info("Step 42 output is not available yet.")
        st.code(
            "python steps\\42_build_inbound_backbone.py `\n"
            "  --warehouse PA2 `\n"
            "  --ltap work\\PA2\\20260101_20260801\\raw\\LTAP_ENRICHED.csv `\n"
            "  --output-dir work\\PA2\\20260101_20260801\\canonical\\inbound",
            language="powershell",
        )
        return

    summary=json.loads(summary_path.read_text(encoding="utf-8"))
    counts=summary.get("counts",{})

    k1,k2,k3,k4=st.columns(4)
    k1.metric("Inbound Orders",f"{counts.get('inbound_orders',0):,}")
    k2.metric("Warehouse Orders",f"{counts.get('warehouse_orders',0):,}")
    k3.metric("Putaway Tasks",f"{counts.get('putaway_tasks',0):,}")
    k4.metric("Receiving Tasks",f"{counts.get('receiving_tasks',0):,}")

    st.markdown("### Canonical Inbound Spine")
    st.markdown(
        """
**Inbound Order / ASN → Warehouse Order → Receiving / Putaway Task → Movement → Inventory Event**

For SAP WM V1, source storage types **901 / 902 / 904** are treated as receiving/interim areas.
Tasks moving from these types into normal storage are classified as **PUTAWAY**.
        """
    )

    if not orders.empty:
        left,right=st.columns(2)
        with left:
            x=orders.groupby("process_type",as_index=False)["warehouse_order_id"].count()
            x=x.rename(columns={"warehouse_order_id":"count"})
            fig=px.bar(x,x="process_type",y="count",color="process_type",
                       color_discrete_sequence=FIORI_PALETTE,title="Inbound Warehouse Orders by Process")
            st.plotly_chart(_fig(fig),use_container_width=True)

        with right:
            x=orders.groupby("status",as_index=False)["warehouse_order_id"].count()
            x=x.rename(columns={"warehouse_order_id":"count"})
            fig=px.bar(x,x="status",y="count",color="status",
                       color_discrete_sequence=FIORI_PALETTE,title="Inbound Warehouse Order Status")
            st.plotly_chart(_fig(fig),use_container_width=True)

        st.markdown("### Inbound Warehouse Orders")
        st.dataframe(
            orders.sort_values("task_count",ascending=False).head(250),
            use_container_width=True,
            hide_index=True,
        )

    if not tasks.empty:
        st.markdown("### Receiving / Putaway Tasks")
        left,right=st.columns(2)
        by_type=tasks.groupby("task_type",as_index=False)["task_id"].count().rename(columns={"task_id":"count"})
        with left:
            fig=px.bar(by_type,x="task_type",y="count",color="task_type",
                       color_discrete_sequence=FIORI_PALETTE,title="Tasks by Inbound Activity")
            st.plotly_chart(_fig(fig),use_container_width=True)

        if "source_storage_type" in tasks.columns:
            x=tasks.groupby(["source_storage_type","destination_storage_type"],as_index=False)["task_id"].count()
            x=x.rename(columns={"task_id":"count"})
            with right:
                fig=px.bar(x,x="source_storage_type",y="count",color="destination_storage_type",
                           color_discrete_sequence=FIORI_PALETTE,title="Receiving Type → Destination Type")
                st.plotly_chart(_fig(fig),use_container_width=True)

        filters=st.columns(3)
        types=sorted(tasks["task_type"].dropna().astype(str).unique())
        statuses=sorted(tasks["status"].dropna().astype(str).unique())
        selected_types=filters[0].multiselect("Task Type",types,default=types)
        selected_status=filters[1].multiselect("Status",statuses,default=statuses)
        search=filters[2].text_input("Material / Inbound Search")

        filtered=tasks[
            tasks["task_type"].astype(str).isin(selected_types)
            & tasks["status"].astype(str).isin(selected_status)
        ].copy()

        if search.strip():
            q=search.strip().lower()
            mask=(
                filtered["material_id"].astype(str).str.lower().str.contains(q,na=False)
                | filtered["warehouse_order_id"].astype(str).str.lower().str.contains(q,na=False)
                | filtered["inbound_order_id"].astype(str).str.lower().str.contains(q,na=False)
            )
            filtered=filtered[mask]

        st.dataframe(filtered.head(500),use_container_width=True,hide_index=True)

    st.markdown("### Inbound Source Mapping")
    st.json({
        "receiving_storage_types":summary.get("receiving_storage_types"),
        "inbound_order_reference_field":summary.get("inbound_order_reference_field"),
        "purchase_order_reference_field":summary.get("purchase_order_reference_field"),
        "supplier_reference_field":summary.get("supplier_reference_field"),
        "classification_rule":summary.get("classification_rule"),
        "notes":summary.get("notes",[]),
    })
