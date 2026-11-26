from pathlib import Path
import streamlit as st
from padc_app.dashboard.te_fiori_theme import page_title
from padc_app.dashboard.inventory_scenario_view_fiori import render_inventory_scenario

def render_inventory_what_if_v2(root:Path):
    page_title(
        "Inventory Placement What-If — Historical Replay",
        "Evaluate travel impact of proposed material/bin moves against the historical route replay.",
        "Historical Simulation",
    )
    st.info(
        "This page is a **historical replay scenario**, not a current-inventory execution plan. "
        "Use Constraint-Aware Slotting for production-aware recommendations and execution readiness."
    )
    render_inventory_scenario(root)
