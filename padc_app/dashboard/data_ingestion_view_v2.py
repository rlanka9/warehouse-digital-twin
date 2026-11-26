from pathlib import Path
import pandas as pd
import streamlit as st

from padc_app.dashboard.te_fiori_theme import page_title
from padc_app.dashboard.dashboard_data_paths import production_root


@st.cache_data(show_spinner=False)
def _pq_rows(path: str):
    try:
        d = pd.read_parquet(path)
        return len(d), len(d.columns)
    except Exception:
        return 0, 0


@st.cache_data(show_spinner=False)
def _csv_rows(path: str):
    try:
        d = pd.read_csv(path, low_memory=False)
        return len(d), len(d.columns)
    except Exception:
        return 0, 0


def render_data_ingestion_v2(root: Path):
    page_title(
        "Data Ingestion & Foundation",
        "Separate historical replay inputs from current production/canonical warehouse state.",
        "Data Architecture",
    )

    hist = Path(root)
    prod = production_root(root)
    raw_hist = hist / "raw"
    staging = prod / "staging"
    canonical = prod / "canonical"

    st.markdown("### End-to-End Data Flow")
    st.code(
        "SAP / WMS Extracts\n"
        "      ↓\n"
        "Step 44A · Staged Parquet\n"
        "      ↓\n"
        "Step 44B · Production Profile\n"
        "      ↓\n"
        "Canonical Warehouse Model\n"
        "      ↓\n"
        "Digital Twin / Replay / What-If / Optimization",
        language=None,
    )

    t1, t2 = st.tabs(["Historical / Simulation Inputs", "Production / Canonical Inputs"])

    with t1:
        st.caption(
            "These inputs support historical replay, graph routing, heatmaps and the original opportunity generation."
        )
        rows = []
        for name in ["LTAK","LTAP","LTAP_OUTBOUND_PICK","LAGP","LQUA","T301"]:
            p = raw_hist / f"{name}.csv"
            if p.exists():
                r, c = _csv_rows(str(p))
                rows.append([name, "Available", f"{r:,}", c, str(p)])
            else:
                rows.append([name, "Not loaded", "-", "-", str(p)])
        st.dataframe(
            pd.DataFrame(rows, columns=["Source","Status","Rows","Columns","Path"]),
            use_container_width=True,
            hide_index=True,
        )

        st.info(
            "Historical LAGP / lane geometry remains the validated location model used by routing. "
            "We intentionally did not re-extract/rebuild LAGP during the production canonical work."
        )

    with t2:
        st.caption(
            "These are the current production extracts staged once to Parquet and then normalized into canonical objects."
        )
        expected = [
            "INBOUND_DELIVERY","OUTBOUND_DELIVERY","LTAP","LQUA","MARA","MARM",
            "MLGN","MLGT","MCH1","MCHA","MCHB","LEIN","T300","T301"
        ]
        rows = []
        for name in expected:
            p = staging / f"{name}.parquet"
            if p.exists():
                r, c = _pq_rows(str(p))
                rows.append([name, "Available", f"{r:,}", c, str(p)])
            else:
                rows.append([name, "Not staged", "-", "-", str(p)])
        st.dataframe(
            pd.DataFrame(rows, columns=["Source","Status","Rows","Columns","Path"]),
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("### Canonical Readiness")
        objects = [
            ("InventorySegment", canonical/"inventory"/"inventory_segment.parquet"),
            ("MaterialProfile", canonical/"inventory"/"material_profile.parquet"),
            ("BatchProfile", canonical/"inventory"/"batch_profile.parquet"),
            ("GoodsMovementEvent", canonical/"gr"/"goods_movement_events.parquet"),
            ("InboundGRProcess", canonical/"inbound_linkage_v2"/"inbound_gr_process.parquet"),
            ("GRWarehouseTaskBridge", canonical/"inbound_linkage_v2"/"gr_to_warehouse_task_bridge.parquet"),
        ]
        st.dataframe(
            pd.DataFrame([
                {"Canonical Object":n, "Status":"Available" if p.exists() else "Not built", "Path":str(p)}
                for n,p in objects
            ]),
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("### Architecture Principle")
    st.success(
        "Historical replay answers **what happened and where travel occurred**. "
        "Production canonical data answers **what the warehouse contains now**. "
        "Optimization combines both, but does not confuse one with the other."
    )
