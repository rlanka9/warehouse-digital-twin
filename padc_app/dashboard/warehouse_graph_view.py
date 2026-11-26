from pathlib import Path
import argparse
import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ZONE_BOXES={
    "E":(0,55,28,95),"W":(35,55,67,95),
    "P":(0,5,28,45),"R":(38,5,66,45),
    "C":(-24,5,-4,45),"F":(72,55,90,95),"L":(72,5,90,45)
}
PACK_ENTRY=(72,34)
PACK_STATIONS={
    "PACK_01":(73,31),"PACK_02":(73,27),"PACK_03":(73,23),
    "PACK_04":(73,19),"PACK_05":(73,15)
}
ASSUMPTIONS=[
("A01","Pick/Pack","Circled yellow horizontal structures are the Pick/Pack work-center area.","Confirm function/name and whether outbound routes terminate here.","Critical"),
("A02","Pick/Pack","Model five logical stations PACK_01..PACK_05.","Confirm actual station count and purpose.","High"),
("A03","Routing","All five stations share one logical PACK_ENTRY.","Confirm actual entrance(s) to Pick/Pack.","Critical"),
("A04","Routing","E/W/P/R reach Pack through a common main travel corridor.","Walk the normal route from each major zone.","Critical"),
("A05","Zones","E/W/P/R are primary outbound picking zones.","Confirm whether C/L/H/F or others routinely pick outbound.","High"),
("A06","Aisles","Aisle-pair from bin structure represents a physical picker lane.","Validate aisle-pair mapping against floor.","High"),
("A07","Cross-aisles","A cross-aisle connects the front ends of adjacent aisle corridors.","Identify every real cross-aisle and accessibility.","Critical"),
("A08","Zone exits","Zone exit is provisional/median corridor until validated.","Identify actual normal exit point(s) for E/W/P/R.","Critical"),
("A09","Dimensions","Column spacing=4 ft; aisle pitch=12 ft.","Measure representative bay and aisle spacing.","High"),
("A10","Travel","Current zone-to-Pack approach distances are provisional.","Measure/pace representative routes to Pack.","Critical"),
("A11","Congestion","Current congestion is relative traffic pressure; lane capacity is uncalibrated.","Capture width, one/two-way use, passing and queue behavior.","Critical"),
("A12","Station assignment","LTAP currently does not assign each pick to PACK_01..05.","Check whether SAP or another system records work-center/station assignment.","High")
]

def _positions(bin_map):
    pos={}
    if not {"zone","aisle_pair","column"}.issubset(bin_map.columns):
        return pos
    for zone,g in bin_map.groupby("zone"):
        zone=str(zone)
        if zone not in ZONE_BOXES: continue
        x0,y0,x1,y1=ZONE_BOXES[zone]
        pairs=sorted(pd.to_numeric(g["aisle_pair"],errors="coerce").dropna().astype(int).unique())
        if not pairs: continue
        cols_all=pd.to_numeric(g["column"],errors="coerce")
        max_col=max(1,int(cols_all.dropna().max())) if cols_all.notna().any() else 1
        for i,pair in enumerate(pairs):
            x=x0+(i+.5)*(x1-x0)/len(pairs)
            pos[(zone,pair,"front")]=(x,y0+1)
            pos[(zone,pair,"back")]=(x,y1-1)
            gp=g[pd.to_numeric(g["aisle_pair"],errors="coerce")==pair]
            for col in sorted(pd.to_numeric(gp["column"],errors="coerce").dropna().astype(int).unique()):
                y=y0+((col-.5)/max_col)*(y1-y0)
                pos[(zone,pair,col)]=(x,y)
    return pos

def _draw(root,selected,show_bins,max_bins):
    bm=pd.read_csv(root/"lanes"/"lane_bin_map.csv",dtype=str,keep_default_na=False,low_memory=False)
    pos=_positions(bm)
    fig=go.Figure()

    for z in selected:
        if z not in ZONE_BOXES: continue
        x0,y0,x1,y1=ZONE_BOXES[z]
        fig.add_shape(type="rect",x0=x0,y0=y0,x1=x1,y1=y1,
                      line=dict(width=2,dash=None if z in "EWPR" else "dot"),
                      fillcolor="rgba(242,140,0,.03)",layer="below")
        fig.add_annotation(x=(x0+x1)/2,y=y1+2,text=f"<b>{z}</b>",showarrow=False)

    for (z,pair,key),xy in list(pos.items()):
        if z not in selected or key!="front": continue
        back=pos.get((z,pair,"back"))
        if back:
            fig.add_trace(go.Scatter(x=[xy[0],back[0]],y=[xy[1],back[1]],mode="lines",
                                     line=dict(width=2),showlegend=False,
                                     hovertemplate=f"{z} aisle pair {pair}<extra></extra>"))

    exits={}
    for z in selected:
        fronts=sorted([(pair,xy) for (zz,pair,key),xy in pos.items() if zz==z and key=="front"])
        if len(fronts)>1:
            fig.add_trace(go.Scatter(x=[v[1][0] for v in fronts],y=[v[1][1] for v in fronts],
                                     mode="lines+markers",line=dict(width=4),marker=dict(size=5),
                                     name=f"{z} assumed cross-aisle"))
        if fronts:
            mid=fronts[len(fronts)//2][1]
            exits[z]=mid
            fig.add_trace(go.Scatter(x=[mid[0]],y=[mid[1]],mode="markers+text",
                                     marker=dict(size=13,symbol="diamond"),
                                     text=[f"{z} EXIT"],textposition="top center",
                                     showlegend=False))

    fig.add_trace(go.Scatter(x=[PACK_ENTRY[0]],y=[PACK_ENTRY[1]],mode="markers+text",
                             marker=dict(size=16,symbol="diamond"),
                             text=["PACK_ENTRY"],textposition="top center",name="Pack entry"))

    for station,xy in PACK_STATIONS.items():
        fig.add_trace(go.Scatter(x=[xy[0]],y=[xy[1]],mode="markers+text",
                                 marker=dict(size=14,symbol="square"),
                                 text=[station],textposition="middle right",
                                 showlegend=False))
        fig.add_trace(go.Scatter(x=[PACK_ENTRY[0],xy[0]],y=[PACK_ENTRY[1],xy[1]],
                                 mode="lines",line=dict(width=2,dash="dot"),
                                 showlegend=False,hoverinfo="skip"))

    for z,xy in exits.items():
        if z in {"E","W","P","R"}:
            fig.add_trace(go.Scatter(x=[xy[0],PACK_ENTRY[0]],y=[xy[1],PACK_ENTRY[1]],
                                     mode="lines",line=dict(width=5,dash="dash"),
                                     showlegend=False,
                                     hovertemplate=f"{z} → PACK_ENTRY (ASSUMED)<extra></extra>"))

    if show_bins:
        sample=bm[bm["zone"].astype(str).isin(selected)].head(max_bins)
        xs=[];ys=[];labels=[]
        for r in sample.itertuples():
            try: key=(str(r.zone),int(r.aisle_pair),int(r.column))
            except: continue
            xy=pos.get(key)
            if xy:
                xs.append(xy[0]);ys.append(xy[1]);labels.append(str(r.storage_bin))
        if xs:
            fig.add_trace(go.Scattergl(x=xs,y=ys,mode="markers",marker=dict(size=4,opacity=.4),
                                       text=labels,name="Bin sample",
                                       hovertemplate="%{text}<extra></extra>"))

    fig.update_layout(height=760,template="plotly_white",margin=dict(l=10,r=10,t=10,b=10),
                      xaxis=dict(visible=False,range=[-28,96]),
                      yaxis=dict(visible=False,range=[0,102],scaleanchor="x",scaleratio=1),
                      legend=dict(orientation="h",y=1.02,x=.01),dragmode="pan")
    return fig,bm

def render_graph_view(root):
    st.markdown("## Warehouse Graph Model")
    st.caption("Assumed PA2 routing topology before the 3 September physical validation.")
    path=root/"lanes"/"lane_bin_map.csv"
    if not path.exists():
        st.error("Run Stage 30 first: lane_bin_map.csv is missing.")
        return
    bm=pd.read_csv(path,dtype=str,keep_default_na=False,low_memory=False)
    zones=sorted(z for z in bm["zone"].astype(str).unique() if z)
    defaults=[z for z in ["E","W","P","R"] if z in zones]
    a,b,c=st.columns([1.5,1,1])
    selected=a.multiselect("Zones",zones,default=defaults)
    show_bins=b.toggle("Show bin sample",False)
    max_bins=c.slider("Max bins",100,2000,500,100)

    graph_path=root/"lanes"/"lane_network.graphml"
    if graph_path.exists():
        g=nx.read_graphml(graph_path)
        k1,k2,k3,k4=st.columns(4)
        k1.metric("Graph Nodes",f"{g.number_of_nodes():,}")
        k2.metric("Graph Edges",f"{g.number_of_edges():,}")
        k3.metric("Mapped Bins",f"{bm['storage_bin'].nunique():,}")
        k4.metric("Calibration","Assumed Physical")

    fig,_=_draw(root,selected,show_bins,max_bins)
    st.plotly_chart(fig,use_container_width=True,
                    config={"displaylogo":False,"scrollZoom":True})

    st.warning("Dashed zone→PACK_ENTRY links, cross-aisle placement and zone exits are assumptions until the Sep 3 warehouse walk.")

    st.markdown("### Assumptions to Validate")
    adf=pd.DataFrame(ASSUMPTIONS,columns=["ID","Area","Current assumption","Validate on Sep 3","Priority"])
    st.dataframe(adf,use_container_width=True,hide_index=True)

    st.markdown("### Suggested Validation Walk")
    st.markdown("""
1. Walk one representative pick from **E → Pick/Pack**.
2. Repeat for **W, P and R**.
3. Mark actual cross-aisles, zone exits and the main travel corridor.
4. Confirm the physical entrance(s) to the circled Pick/Pack area.
5. Confirm whether the five yellow structures are five separate stations/lanes.
6. Check whether orders/picks are assigned to a specific station or to a common consolidation point.
7. Measure or pace one representative route from each major zone.
8. Observe width, passing, one-way restrictions and congestion at the main merge points.
""")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",required=True)
    a=p.parse_args()
    st.set_page_config(page_title="PA2 Warehouse Graph Model",page_icon="🕸️",layout="wide")
    render_graph_view(Path(a.root))

if __name__=="__main__":
    main()
