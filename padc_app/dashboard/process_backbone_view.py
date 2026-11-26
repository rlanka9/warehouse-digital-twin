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

def render_process_backbone(root:Path):
    page_title(
        "Warehouse Process Backbone",
        "Trace business demand into executable warehouse work using the canonical model.",
        "Step 41"
    )

    out=root/"canonical"/"process"
    summary_path=out/"process_backbone_summary.json"
    tasks=_read(out/"process_tasks.csv")
    orders=_read(out/"process_warehouse_orders.csv")

    if not summary_path.exists():
        st.info("Step 41 output is not available yet.")
        st.code(
            "python steps\\41_build_process_backbone.py `\n"
            "  --warehouse PA2 `\n"
            "  --ltap work\\PA2\\20260101_20260801\\raw\\LTAP_ENRICHED.csv `\n"
            "  --output-dir work\\PA2\\20260101_20260801\\canonical\\process",
            language="powershell",
        )
        return

    summary=json.loads(summary_path.read_text(encoding="utf-8"))
    counts=summary.get("counts",{})

    k1,k2,k3,k4=st.columns(4)
    k1.metric("Outbound Orders",f"{counts.get('outbound_orders',0):,}")
    k2.metric("Warehouse Orders",f"{counts.get('warehouse_orders',0):,}")
    k3.metric("Warehouse Tasks",f"{counts.get('warehouse_tasks',0):,}")
    k4.metric("Confirmed Tasks",f"{counts.get('confirmed_tasks',0):,}")

    st.markdown("### Canonical Process Spine")
    st.markdown(
        """
**Outbound Order → Warehouse Order → Warehouse Task → Movement → Inventory Event**

For SAP WM V1, a **Transfer Order** is mapped to canonical `WarehouseOrder`,
and each **Transfer Order Item** is mapped to canonical `WarehouseTask`.
        """
    )

    if not orders.empty:
        left,right=st.columns(2)
        with left:
            x=orders.groupby("process_type",as_index=False)["warehouse_order_id"].count()
            x=x.rename(columns={"warehouse_order_id":"count"})
            fig=px.bar(x,x="process_type",y="count",color="process_type",
                       color_discrete_sequence=FIORI_PALETTE,title="Warehouse Orders by Process Type")
            st.plotly_chart(_fig(fig),use_container_width=True)

        with right:
            x=orders.groupby("status",as_index=False)["warehouse_order_id"].count()
            x=x.rename(columns={"warehouse_order_id":"count"})
            fig=px.bar(x,x="status",y="count",color="status",
                       color_discrete_sequence=FIORI_PALETTE,title="Warehouse Order Status")
            st.plotly_chart(_fig(fig),use_container_width=True)

        st.markdown("### Warehouse Orders")
        st.dataframe(
            orders.sort_values("task_count",ascending=False).head(250),
            use_container_width=True,
            hide_index=True,
        )

    if not tasks.empty:
        st.markdown("### Warehouse Tasks")
        filters=st.columns(3)
        task_types=sorted(tasks["task_type"].dropna().astype(str).unique())
        statuses=sorted(tasks["status"].dropna().astype(str).unique())
        selected_types=filters[0].multiselect("Task Type",task_types,default=task_types)
        selected_status=filters[1].multiselect("Status",statuses,default=statuses)
        search=filters[2].text_input("Material / Order Search")

        filtered=tasks[
            tasks["task_type"].astype(str).isin(selected_types)
            & tasks["status"].astype(str).isin(selected_status)
        ].copy()

        if search.strip():
            q=search.strip().lower()
            mask=(
                filtered["material_id"].astype(str).str.lower().str.contains(q,na=False)
                | filtered["warehouse_order_id"].astype(str).str.lower().str.contains(q,na=False)
                | filtered["outbound_order_id"].astype(str).str.lower().str.contains(q,na=False)
            )
            filtered=filtered[mask]

        st.dataframe(filtered.head(500),use_container_width=True,hide_index=True)

    st.markdown("### Source-System Mapping")
    st.json({
        "source_system":summary.get("source_system"),
        "outbound_order_reference_field":summary.get("outbound_order_reference_field"),
        "warehouse_order_mapping":summary.get("warehouse_order_mapping"),
        "warehouse_task_mapping":summary.get("warehouse_task_mapping"),
        "notes":summary.get("notes",[]),
    })
