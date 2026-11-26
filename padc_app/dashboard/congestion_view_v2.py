from pathlib import Path
import streamlit as st
from padc_app.dashboard.te_fiori_theme import page_title
from padc_app.dashboard.lane_congestion_view_stage32 import render_lane_congestion

def render_congestion_v2(congestion_dir:Path):
    page_title(
        "Congestion & Traffic Pressure",
        "Explore historical lane traffic; physical congestion remains pending warehouse calibration.",
        "Exploratory Model",
    )
    st.warning(
        "Current congestion is **relative traffic pressure**, not yet a validated physical queue/capacity model. "
        "Warehouse visit: confirm hot aisles, peak times, one-way rules, forklift/pedestrian conflicts and practical lane capacity."
    )
    render_lane_congestion(congestion_dir)
