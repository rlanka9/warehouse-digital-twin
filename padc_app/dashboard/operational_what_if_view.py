from pathlib import Path
import streamlit as st
from padc_app.dashboard.te_fiori_theme import page_title
from padc_app.dashboard.integrated_what_if_view import render_integrated_what_if

def render_operational_what_if(root:Path):
    page_title(
        "Operational What-If",
        "Combine scenario signals across travel, inventory and operational effects.",
        "Integrated Decision Support",
    )
    st.info(
        "Interpret this page as a scenario-combination workspace. "
        "Travel and canonical constraints are mature; replenishment and congestion remain calibration inputs until the warehouse visit."
    )
    render_integrated_what_if(root)
