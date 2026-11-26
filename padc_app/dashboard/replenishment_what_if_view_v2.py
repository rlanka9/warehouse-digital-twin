from pathlib import Path
import streamlit as st
from padc_app.dashboard.te_fiori_theme import page_title
from padc_app.dashboard.replenishment_what_if_view import render_replenishment_what_if

def render_replenishment_what_if_v2(root:Path):
    page_title(
        "Replenishment What-If — Calibration Pending",
        "Explore replenishment cost estimates while holding final optimizer weighting until onsite validation.",
        "Warehouse Visit Validation",
    )
    st.warning(
        "Replenishment is **not yet included in the final slotting score**. "
        "Validate whether replenishment is night/day/mixed, scheduled vs demand-triggered, "
        "pallet/case/each UOM, forward-pick min/max and emergency replenishment."
    )
    render_replenishment_what_if(root)
