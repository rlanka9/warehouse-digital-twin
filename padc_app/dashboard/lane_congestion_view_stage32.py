from __future__ import annotations
from pathlib import Path
import re
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

ZONE_LAYOUT={
"E":{"x0":0,"x1":300,"y0":420,"y1":700,"validated":True},
"W":{"x0":360,"x1":680,"y0":420,"y1":700,"validated":True},
"P":{"x0":0,"x1":300,"y0":40,"y1":350,"validated":True},
"R":{"x0":380,"x1":650,"y0":40,"y1":350,"validated":True},
"C":{"x0":-250,"x1":-40,"y0":40,"y1":350,"validated":False},
"F":{"x0":720,"x1":900,"y0":420,"y1":700,"validated":False},
"L":{"x0":720,"x1":900,"y0":40,"y1":350,"validated":False},
}
COLORS={"LOW":"#1d4ed8","MEDIUM":"#22c55e","HIGH":"#facc15","VERY_HIGH":"#f97316","CRITICAL":"#ef4444","UNCALIBRATED":"#94a3b8"}
AISLE_RE=re.compile(r"^LANE::(?P<zone>[^:]+)::AISLE::(?P<pair>\d+)::C(?P<c1>\d+)-C(?P<c2>\d+)$")
CROSS_RE=re.compile(r"^LANE::(?P<zone>[^:]+)::CROSS::A(?P<a1>\d+)-A(?P<a2>\d+)$")
EXIT_RE=re.compile(r"^LANE::(?P<zone>[^:]+)::ZONE_EXIT$")
PACK_RE=re.compile(r"^LANE::(?P<zone>[^:]+)::PACK_APPROACH$")

def _read_optional(path:Path,dtype=None):
    return pd.read_csv(path,dtype=dtype,low_memory=False) if path.exists() else None

def _first_col(df,names):
    if df is None:return None
    return next((n for n in names if n in df.columns),None)

def _sev(v):
    if pd.isna(v):return "UNCALIBRATED"
    v=float(v)
    if v>=1:return "CRITICAL"
    if v>=.85:return "VERY_HIGH"
    if v>=.65:return "HIGH"
    if v>=.4:return "MEDIUM"
    return "LOW"

def _zone_pairs(master):
    result={}
    if master is None:return result
    for z in master["zone"].dropna().astype(str).unique():
        pairs=set()
        for lid in master[master["zone"].astype(str)==z]["lane_id"].astype(str):
            m=AISLE_RE.match(lid)
            if m:pairs.add(int(m.group("pair")));continue
            m=CROSS_RE.match(lid)
            if m:pairs|={int(m.group("a1")),int(m.group("a2"))}
        result[z]=sorted(pairs)
    return result

def _pair_x(zone,pair,pairs):
    spec=ZONE_LAYOUT.get(zone)
    if not spec:return None
    ps=pairs.get(zone,[])
    if not ps:return (spec["x0"]+spec["x1"])/2
    idx={p:i for i,p in enumerate(ps)}.get(int(pair),0)
    pitch=(spec["x1"]-spec["x0"])/max(len(ps),1)
    return spec["x0"]+(idx+.5)*pitch

def _column_y(zone,col,master):
    spec=ZONE_LAYOUT.get(zone)
    if not spec:return None
    vals=[]
    for lid in master[master["zone"].astype(str)==zone]["lane_id"].astype(str):
        m=AISLE_RE.match(lid)
        if m:vals += [int(m.group("c1")),int(m.group("c2"))]
    maxc=max(vals) if vals else 1
    return spec["y0"]+((float(col)-.5)/maxc)*(spec["y1"]-spec["y0"])

def _exit(zone):
    spec=ZONE_LAYOUT.get(zone)
    return None if not spec else ((spec["x0"]+spec["x1"])/2,spec["y0"]-22)

def _geom(lid,master,pairs):
    m=AISLE_RE.match(str(lid))
    if m:
        z=m.group("zone");p=int(m.group("pair"));c1=int(m.group("c1"));c2=int(m.group("c2"))
        x=_pair_x(z,p,pairs);y1=_column_y(z,c1,master);y2=_column_y(z,c2,master)
        if None not in (x,y1,y2):return z,"AISLE",x,y1,x,y2
    m=CROSS_RE.match(str(lid))
    if m:
        z=m.group("zone");a1=int(m.group("a1"));a2=int(m.group("a2"));x1=_pair_x(z,a1,pairs);x2=_pair_x(z,a2,pairs);spec=ZONE_LAYOUT.get(z)
        if spec and None not in (x1,x2):return z,"CROSS_AISLE",x1,spec["y0"]-5,x2,spec["y0"]-5
    m=EXIT_RE.match(str(lid))
    if m:
        z=m.group("zone");spec=ZONE_LAYOUT.get(z);e=_exit(z)
        if spec and e:return z,"ZONE_EXIT",(spec["x0"]+spec["x1"])/2,spec["y0"]-5,e[0],e[1]
    m=PACK_RE.match(str(lid))
    if m:
        z=m.group("zone");e=_exit(z)
        if e:return z,"PACK_APPROACH",e[0],e[1],340,-35
    return None

def _background(fig,zones):
    for z in zones:
        spec=ZONE_LAYOUT.get(z)
        if not spec:continue
        fig.add_shape(type="rect",x0=spec["x0"],x1=spec["x1"],y0=spec["y0"],y1=spec["y1"],
                      line=dict(color="rgba(245,158,11,.55)" if spec["validated"] else "rgba(148,163,184,.4)",width=2,dash=None if spec["validated"] else "dot"),
                      fillcolor="rgba(15,23,42,.18)",layer="below")
        fig.add_annotation(x=(spec["x0"]+spec["x1"])/2,y=spec["y1"]+18,
                           text=f"<b>{z}</b>" if spec["validated"] else f"<b>{z}</b> (schematic)",
                           showarrow=False,font=dict(color="#f8fafc",size=15))
    fig.add_annotation(x=340,y=-35,text="<b>PACK / SHIPPING</b>",showarrow=False,
                       font=dict(color="#f8fafc",size=14),bgcolor="rgba(30,41,59,.75)",bordercolor="#475569",borderpad=6)

def _metric_frame(agg,windowed,window,label):
    if window=="AGGREGATE":
        return agg.copy(),{"Total Traffic":"traversals","Peak 15-min Traffic":"peak_window_traversals","Relative Congestion":"peak_traffic_intensity","Capacity Utilization":"utilization"}[label]
    f=windowed[windowed["time_window"].astype(str)==window].copy()
    return f,("utilization" if label=="Capacity Utilization" else "traffic_intensity" if label=="Relative Congestion" else "traversals")

def render_lane_congestion(congestion_dir:Path):
    st.markdown("## Lane Congestion Analysis")
    st.caption("Interactive PA2 travel-network heatmap reconstructed from SAP WM pick routes.")

    root=congestion_dir.parents[1]
    master=_read_optional(root/"lanes"/"lane_master.csv",dtype={"lane_id":str,"lane_type":str,"zone":str})
    agg=_read_optional(congestion_dir/"congestion_by_lane.csv")
    windowed=_read_optional(congestion_dir/"congestion_by_lane_window.csv")
    hourly=_read_optional(congestion_dir/"congestion_by_hour.csv")

    if agg is None or agg.empty:
        st.info("Run Stage 31 first.");return

    c1,c2,c3,c4=st.columns([1.4,1.35,1.35,1.1])
    label=c1.selectbox("Map metric",["Total Traffic","Peak 15-min Traffic","Relative Congestion","Capacity Utilization"],index=2,key="s32_metric")

    windows=["AGGREGATE"];peak=None
    if windowed is not None and len(windowed):
        valid=sorted(w for w in windowed["time_window"].dropna().astype(str).unique() if w!="UNKNOWN")
        if valid:
            busiest=windowed[windowed["time_window"].astype(str)!="UNKNOWN"].groupby("time_window")["traversals"].sum().sort_values(ascending=False)
            peak=str(busiest.index[0]);windows+=valid
    selected=c2.selectbox("Time window",windows,index=windows.index(peak) if peak in windows else 0,key="s32_window")

    types=sorted(agg["lane_type"].dropna().astype(str).unique())
    sel_types=c3.multiselect("Lane types",types,default=types,key="s32_types")
    zones=sorted(agg["zone"].dropna().astype(str).unique())
    sel_zones=c4.multiselect("Zones",zones,default=zones,key="s32_zones")

    frame,metric=_metric_frame(agg,windowed,selected,label)
    frame=frame[frame["lane_type"].astype(str).isin(sel_types)&frame["zone"].astype(str).isin(sel_zones)].copy()
    if metric not in frame.columns:
        metric="traversals"
    frame[metric]=pd.to_numeric(frame[metric],errors="coerce")
    if label=="Capacity Utilization" and frame[metric].notna().sum()==0:
        st.warning("Lane capacities are not calibrated yet. Use Relative Congestion for the current hotspot proxy.")

    k1,k2,k3,k4,k5=st.columns(5)
    k1.metric("Active Lanes",f"{frame['lane_id'].nunique():,}")
    k2.metric("Traversals",f"{pd.to_numeric(frame['traversals'],errors='coerce').fillna(0).sum():,.0f}")
    peak_lane=frame.sort_values(metric,ascending=False)["lane_id"].iloc[0] if len(frame) and frame[metric].notna().any() else "—"
    k3.metric("Peak Lane",str(peak_lane).replace("LANE::",""))
    peak_val=float(frame[metric].max()) if len(frame) and frame[metric].notna().any() else 0
    k4.metric(label,f"{peak_val:,.2f}" if "Congestion" in label or "Utilization" in label else f"{peak_val:,.0f}")
    k5.metric("Capacity-Calibrated",f"{int(frame['capacity'].notna().sum()) if 'capacity' in frame.columns else 0:,}")

    st.markdown("### Interactive Lane Heatmap")
    if master is None or master.empty:
        st.warning("lane_master.csv not found; physical lane map requires Stage 30 output.")
    else:
        pairs=_zone_pairs(master)
        vals=frame[metric].dropna()
        vmax=max(float(vals.quantile(.95)) if len(vals) else 1,float(vals.max())*.3 if len(vals) else 1,1e-9)
        rows=[]
        for _,r in frame.iterrows():
            g=_geom(r["lane_id"],master,pairs)
            if not g:continue
            z,lt,x1,y1,x2,y2=g
            v=r.get(metric)
            ratio=None if pd.isna(v) else min(float(v)/vmax,1.25)
            sev=_sev(float(v)) if label=="Capacity Utilization" and not pd.isna(v) else _sev(ratio)
            rows.append({**r.to_dict(),"x1":x1,"y1":y1,"x2":x2,"y2":y2,"_metric":v,"_ratio":ratio,"_severity":sev})
        plot=pd.DataFrame(rows)

        fig=go.Figure();_background(fig,sel_zones)
        if len(plot):
            order={"UNCALIBRATED":0,"LOW":1,"MEDIUM":2,"HIGH":3,"VERY_HIGH":4,"CRITICAL":5}
            plot["_order"]=plot["_severity"].map(order).fillna(0)
            for _,r in plot.sort_values("_order").iterrows():
                width=2.5 if r["_ratio"] is None else 2.5+7*min(float(r["_ratio"]),1)
                hover=f"<b>{r['lane_id']}</b><br>Type: {r.get('lane_type','')}<br>Zone: {r.get('zone','')}<br>{label}: {'N/A' if pd.isna(r['_metric']) else f'{float(r['_metric']):,.3f}'}<br>Traversals: {float(r.get('traversals',0)):,.0f}"
                fig.add_trace(go.Scatter(x=[r["x1"],r["x2"]],y=[r["y1"],r["y2"]],mode="lines",
                                         line=dict(color=COLORS.get(r["_severity"],"#94a3b8"),width=width),
                                         hovertemplate=hover+"<extra></extra>",showlegend=False))
        for lab in ["LOW","MEDIUM","HIGH","VERY_HIGH","CRITICAL"]:
            fig.add_trace(go.Scatter(x=[None],y=[None],mode="lines",line=dict(color=COLORS[lab],width=7),name=lab.replace("_"," ").title()))
        fig.update_layout(height=720,margin=dict(l=10,r=10,t=10,b=10),paper_bgcolor="#07111c",plot_bgcolor="#07111c",
                          xaxis=dict(visible=False,range=[-280,930]),yaxis=dict(visible=False,range=[-80,750],scaleanchor="x",scaleratio=1),
                          legend=dict(orientation="h",y=1.02,x=.02,font=dict(color="#e5edf5"),bgcolor="rgba(0,0,0,0)"))
        st.plotly_chart(fig,use_container_width=True,config={"displaylogo":False,"scrollZoom":True})
        st.caption("E/W/P/R follow the supplied PA2 topology. C/F/L are schematic until physically validated. Red means high relative traffic pressure, not yet a validated physical queue.")

    left,right=st.columns([1.45,1])
    with left:
        st.markdown("### Top Choke Points")
        top=frame.sort_values(metric,ascending=False).head(20)
        cols=[c for c in ["lane_id","lane_type","zone","traversals","peak_window_traversals","peak_traffic_intensity","capacity","utilization","severity"] if c in top.columns]
        st.dataframe(top[cols],use_container_width=True,hide_index=True)
    with right:
        st.markdown("### Traffic by Hour")
        if hourly is not None and len(hourly):
            x=_first_col(hourly,["hour","time_window"]);y=_first_col(hourly,["pick_events","traversals"])
            if x and y:st.plotly_chart(px.area(hourly,x=x,y=y,markers=True),use_container_width=True)

    with st.expander("How to interpret this map"):
        st.markdown("""
**Total Traffic** = cumulative lane traversals.

**Peak 15-min Traffic** = busiest observed 15-minute count on each lane.

**Relative Congestion** = traffic pressure relative to the 95th-percentile traffic level for that lane type.

**Capacity Utilization** becomes the true congestion measure after physical lane capacities are calibrated.

A red lane today means **high relative traffic pressure**, not yet a validated queue or blockage.
""")
