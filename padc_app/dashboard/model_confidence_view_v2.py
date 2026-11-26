from pathlib import Path
import pandas as pd
import streamlit as st

from padc_app.dashboard.te_fiori_theme import page_title
from padc_app.dashboard.dashboard_data_paths import production_root


def render_model_confidence_v2(root: Path):
    page_title(
        "Model Confidence & Warehouse Calibration",
        "Show which parts of the digital twin are data-grounded and which still require onsite validation.",
        "Visit Readiness",
    )

    hist = Path(root)
    prod = production_root(root)
    can = prod/"canonical"

    rows = [
        ["Historical transfer-order execution", "SAP LTAP/LTAK", "HIGH",
         (hist/"raw"/"LTAP_OUTBOUND_PICK.csv").exists() or (prod/"staging"/"LTAP.parquet").exists(),
         "Actual warehouse execution history"],
        ["Current inventory / quants", "SAP LQUA → InventorySegment", "HIGH",
         (can/"inventory"/"inventory_segment.parquet").exists(),
         "Current production snapshot"],
        ["Material master", "MARA/MARM/MLGN", "HIGH",
         (can/"inventory"/"material_profile.parquet").exists(),
         "Production master-data foundation"],
        ["Batch / shelf-life", "MCHA/MCH1 + LQUA SLED", "HIGH",
         (can/"inventory"/"batch_profile.parquet").exists(),
         "FEFO only where valid expiry exists"],
        ["Inbound deliveries", "Production inbound extract", "HIGH",
         (prod/"staging"/"INBOUND_DELIVERY.parquet").exists(),
         "Business-document layer"],
        ["Outbound deliveries", "Production outbound extract", "HIGH",
         (prod/"staging"/"OUTBOUND_DELIVERY.parquet").exists(),
         "Business-document layer"],
        ["Goods receipt events", "MKPF/MSEG canonical GR", "HIGH",
         (can/"gr"/"goods_movement_events.parquet").exists(),
         "Actual inventory events"],
        ["GR → warehouse-task linkage", "GR + LTAP evidence", "MEDIUM/HIGH",
         (can/"inbound_linkage_v2"/"gr_to_warehouse_task_bridge.parquet").exists(),
         "Strong exact linkage, some derived matching"],
        ["Bin / lane topology", "Existing PA2 graph + historical LAGP", "MEDIUM",
         (hist/"lanes"/"lane_network.graphml").exists(),
         "Needs onsite path validation"],
        ["Travel model", "Graph replay + walking/handling assumptions", "MEDIUM",
         True, "Calibrate real operator routes and exceptions"],
        ["Replenishment behavior", "Current Step 39 assumptions", "LOW / PENDING",
         True, "Validate night/day/mixed, triggers, UOM, min/max"],
        ["Congestion behavior", "Relative traffic pressure", "LOW / PENDING",
         True, "Validate capacities, queues, peaks and conflicts"],
    ]

    df = pd.DataFrame(rows, columns=["Model Element","Evidence / Source","Confidence","Available","Calibration Note"])
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown("### Warehouse Visit Priorities")
    st.warning(
        "**Highest-value validation:** replenishment timing/process, aisle restrictions, "
        "operator route behavior, congestion hot spots, physical material constraints, and FIFO/FEFO overrides."
    )

    st.markdown("### Interpretation")
    st.info(
        "High confidence means the fact is grounded in production or historical SAP data. "
        "Medium means the structure is data-grounded but physical behavior still needs validation. "
        "Low/Pending means the current model uses assumptions and should not yet drive final optimization weighting."
    )
