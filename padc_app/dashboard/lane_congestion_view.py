from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

def _read_optional(path: Path):
    return pd.read_csv(path, low_memory=False) if path.exists() else None

def _first_col(df, names):
    if df is None: return None
    return next((n for n in names if n in df.columns), None)

def _severity(x):
    if x >= 1.0: return "CRITICAL"
    if x >= .85: return "HIGH"
    if x >= .65: return "MEDIUM"
    return "LOW"

def render_lane_congestion(congestion_dir: Path):
    st.markdown("## Lane Congestion Analysis")
    st.caption("Congestion is modeled on aisle lanes, cross-aisles, intersections, merge points and pack/shipping approaches.")

    lane = _read_optional(congestion_dir/"congestion_by_lane.csv")
    if lane is None:
        lane = _read_optional(congestion_dir/"congestion_by_edge.csv")
    aisle = _read_optional(congestion_dir/"congestion_by_aisle.csv")
    hourly = _read_optional(congestion_dir/"congestion_by_hour.csv")

    inferred = False
    if lane is None and aisle is not None:
        lane = aisle.copy()
        key = _first_col(lane, ["aisle_key","lane_id","edge_id"])
        uses = _first_col(lane, ["route_uses","traversals","traffic"])
        if key and uses:
            lane = lane.rename(columns={key:"lane_id",uses:"traversals"})
            lane["lane_type"]="AISLE"
            inferred=True

    if lane is None or lane.empty:
        st.info("No congestion output found. Lane replay should write results/congestion/congestion_by_lane.csv.")
        return

    lane_id=_first_col(lane,["lane_id","aisle_key","edge_id","segment_id"])
    traffic=_first_col(lane,["traversals","route_uses","traffic","moves"])
    lane_type=_first_col(lane,["lane_type","type","segment_type"])
    capacity=_first_col(lane,["capacity","capacity_per_window","lane_capacity"])
    utilization=_first_col(lane,["utilization","utilization_pct","congestion_score"])
    zone=_first_col(lane,["zone","zone_code"])

    if not lane_id or not traffic:
        st.warning("Congestion file needs a lane ID and traffic field.")
        st.dataframe(lane.head(100),use_container_width=True,hide_index=True)
        return

    lane[traffic]=pd.to_numeric(lane[traffic],errors="coerce").fillna(0)
    if capacity:
        lane[capacity]=pd.to_numeric(lane[capacity],errors="coerce")
    if utilization:
        lane[utilization]=pd.to_numeric(lane[utilization],errors="coerce")
        lane["_util"]=lane[utilization]/100 if "pct" in utilization.lower() else lane[utilization]
    elif capacity:
        lane["_util"]=lane[traffic]/lane[capacity].replace(0,pd.NA)
    else:
        lane["_util"]=pd.NA

    lane["_severity"]=lane["_util"].fillna(0).map(_severity) if lane["_util"].notna().any() else "TRAFFIC_ONLY"

    c1,c2,c3,c4=st.columns(4)
    c1.metric("Active Lanes",f"{(lane[traffic]>0).sum():,}")
    c2.metric("Total Traversals",f"{lane[traffic].sum():,.0f}")
    c3.metric("Peak Lane Traffic",f"{lane[traffic].max():,.0f}")
    c4.metric("High/Critical Lanes",f"{(lane['_util']>=.85).sum():,}" if lane["_util"].notna().any() else "Calibration needed")

    if inferred:
        st.warning("Using current Stage 21 aisle route-use counts as lane traffic. This shows traffic density; true congestion requires calibrated lane capacity.")

    f1,f2,f3=st.columns(3)
    types=sorted(lane[lane_type].dropna().astype(str).unique()) if lane_type else []
    sel_types=f1.multiselect("Lane type",types,default=types) if types else []
    zones=sorted(lane[zone].dropna().astype(str).unique()) if zone else []
    sel_zones=f2.multiselect("Zone",zones,default=zones) if zones else []
    top_n=f3.slider("Top lanes",5,50,20,5)

    filtered=lane.copy()
    if lane_type and sel_types: filtered=filtered[filtered[lane_type].astype(str).isin(sel_types)]
    if zone and sel_zones: filtered=filtered[filtered[zone].astype(str).isin(sel_zones)]
    top=filtered.sort_values(traffic,ascending=False).head(top_n)

    st.markdown("### Lane Traffic & Choke Points")
    fig=px.bar(top.iloc[::-1],x=traffic,y=lane_id,orientation="h",
               color="_severity" if lane["_util"].notna().any() else None,
               hover_data=[c for c in [lane_type,zone,capacity,utilization] if c])
    fig.update_layout(height=max(420,22*len(top)),margin=dict(l=10,r=10,t=20,b=10))
    st.plotly_chart(fig,use_container_width=True)

    left,right=st.columns([1.45,1])
    with left:
        st.markdown("### Congestion Profile")
        if hourly is not None and not hourly.empty:
            h=_first_col(hourly,["hour","time_window","window","timestamp"])
            p=_first_col(hourly,["pick_events","traversals","moves","traffic"])
            if h and p:
                hourly[p]=pd.to_numeric(hourly[p],errors="coerce").fillna(0)
                st.plotly_chart(px.area(hourly,x=h,y=p,markers=True),use_container_width=True)
            else:
                st.dataframe(hourly.head(50),use_container_width=True,hide_index=True)
        else:
            st.info("Windowed lane traffic will appear here after lane replay.")

    with right:
        st.markdown("### Congestion Logic")
        st.markdown("""
**Traffic** = route traversals through a lane.

**Utilization** = traffic relative to lane capacity.

**Congestion** = simultaneous demand approaching/exceeding capacity.

Hotspots are expected at aisle exits, cross-aisles, intersections, merges and pack/shipping approaches.
""")

    st.markdown("### Lane Detail")
    cols=[c for c in [lane_id,lane_type,zone,traffic,capacity,utilization,"_severity"] if c]
    detail=filtered.sort_values(traffic,ascending=False)[cols].rename(columns={"_severity":"severity"})
    st.dataframe(detail,use_container_width=True,hide_index=True)

    st.markdown("### Lane Network Model")
    network=pd.DataFrame([
        ["AISLE","Rack-face travel lane","Bin access / picker movement"],
        ["CROSS_AISLE","Connects multiple aisles","Shared traffic / merge pressure"],
        ["INTERSECTION","Lane crossing or junction","Conflict / waiting point"],
        ["MAIN","Primary travel spine","High shared route volume"],
        ["PACK_APPROACH","Approach to pack","Queue / convergence"],
        ["SHIPPING_APPROACH","Approach to shipping","Outbound convergence"],
    ],columns=["Lane Type","Digital Twin Meaning","Congestion Role"])
    st.dataframe(network,use_container_width=True,hide_index=True)
