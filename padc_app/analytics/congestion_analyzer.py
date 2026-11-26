from __future__ import annotations
from collections import Counter
from functools import lru_cache
from pathlib import Path
import json, networkx as nx, pandas as pd


class CongestionAnalyzer:
    def __init__(self,graph,warehouse):
        self.graph=graph; self.warehouse=warehouse; self.shipping=f"SHIPPING::{warehouse}"
        self.routing=nx.subgraph_view(graph,filter_edge=lambda s,t: bool(graph.edges[s,t].get("walkable",True)))
    @lru_cache(maxsize=50000)
    def path(self,node):
        return nx.shortest_path(self.routing,self.shipping,node,weight="distance_ft")
    def analyze(self,events):
        edge_usage=Counter(); aisle_usage=Counter(); hourly=Counter(); unrouted=0
        for e in events:
            if not e.source_bin: continue
            node=f"BIN::{self.warehouse}::{e.source_type}::{e.source_bin}"
            try: route=self.path(node)
            except (nx.NetworkXNoPath,nx.NodeNotFound): unrouted+=1; continue
            hourly[e.timestamp.hour if e.timestamp is not None else -1]+=1
            for left,right in zip(route,route[1:]):
                edge_usage[tuple(sorted((left,right)))]+=1
                for candidate in (left,right):
                    if candidate.startswith("AISLE::"):
                        p=candidate.split("::"); aisle_usage[f"{p[2]}/{p[3]}"]+=1
        edge_df=pd.DataFrame([{"from":a,"to":b,"edge_type":self.graph.edges[a,b].get("edge_type",""),"distance_ft":float(self.graph.edges[a,b].get("distance_ft",0)),
                               "route_uses":count,"weighted_burden_ft":round(count*float(self.graph.edges[a,b].get("distance_ft",0)),2)} for (a,b),count in edge_usage.items()])
        if not edge_df.empty: edge_df=edge_df.sort_values(["route_uses","weighted_burden_ft"],ascending=[False,False]).reset_index(drop=True)
        aisle_df=pd.DataFrame([{"aisle_key":k,"route_uses":v} for k,v in aisle_usage.items()])
        if not aisle_df.empty: aisle_df=aisle_df.sort_values("route_uses",ascending=False).reset_index(drop=True)
        hourly_df=pd.DataFrame([{"hour":h,"pick_events":c} for h,c in sorted(hourly.items())])
        peak_hour=int(hourly_df.loc[hourly_df["pick_events"].idxmax(),"hour"]) if not hourly_df.empty else None
        summary={"unrouted_events":unrouted,"edges_used":len(edge_df),"aisles_used":len(aisle_df),"peak_hour":peak_hour,
                 "peak_hour_pick_events":int(hourly_df["pick_events"].max()) if not hourly_df.empty else 0,
                 "top_10_aisles":aisle_df.head(10).to_dict("records") if not aisle_df.empty else [],
                 "top_10_edges":edge_df.head(10).to_dict("records") if not edge_df.empty else []}
        return edge_df,aisle_df,hourly_df,summary


def export_congestion(edge_df,aisle_df,hourly_df,summary,output_dir):
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    paths={"edge":out/"congestion_by_edge.csv","aisle":out/"congestion_by_aisle.csv","hourly":out/"congestion_by_hour.csv","summary":out/"congestion_summary.json"}
    edge_df.to_csv(paths["edge"],index=False); aisle_df.to_csv(paths["aisle"],index=False); hourly_df.to_csv(paths["hourly"],index=False)
    paths["summary"].write_text(json.dumps(summary,indent=2),encoding="utf-8"); return paths
