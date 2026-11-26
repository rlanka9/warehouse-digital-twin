from __future__ import annotations
from pathlib import Path
import json
import math

import networkx as nx
import pandas as pd

from padc_app.simulation.scenario_engine import (
    ScenarioDefinition,
    expand_demand,
    build_timestamp,
    first_col,
)


def load_moves(path):
    if path is None:
        return pd.DataFrame(columns=["material","source_bin","target_bin"])
    p=Path(path)
    if not p.exists():
        return pd.DataFrame(columns=["material","source_bin","target_bin"])
    moves=pd.read_csv(p,dtype=str,keep_default_na=False,low_memory=False)
    for c in ["material","source_bin","target_bin"]:
        if c not in moves.columns:
            if c=="source_bin":
                moves[c]=""
            else:
                raise KeyError(f"Scenario moves file missing {c}")
        moves[c]=moves[c].astype(str).str.strip()
    moves["source_bin"]=moves["source_bin"].str.upper()
    moves["target_bin"]=moves["target_bin"].str.upper()
    return moves[(moves["material"]!="")&(moves["target_bin"]!="")].copy()


def evaluate_integrated_scenario(
    ltap_path,
    lane_graph_path,
    bin_map_path,
    scenario: ScenarioDefinition,
    moves_path=None,
    window_minutes=15,
):
    events=pd.read_csv(ltap_path,dtype=str,keep_default_na=False,low_memory=False)
    graph=nx.read_graphml(lane_graph_path)
    bm=pd.read_csv(bin_map_path,dtype=str,keep_default_na=False,low_memory=False)
    moves=load_moves(moves_path)

    mc=first_col(events,["MATNR","material"])
    bc=first_col(events,["VLPLA","source_bin","storage_bin"])
    if not bc:
        raise KeyError("LTAP requires VLPLA/source_bin")

    exact={}
    matwide={}
    for r in moves.itertuples():
        if r.source_bin:
            exact[(r.material,r.source_bin)]=r.target_bin
        else:
            matwide[r.material]=r.target_bin

    # Apply virtual slotting before demand expansion.
    working=events.copy()
    working["_original_source_bin"]=working[bc].astype(str).str.strip().str.upper()
    working["_scenario_source_bin"]=working["_original_source_bin"]

    if len(moves) and mc:
        def remap(row):
            m=str(row[mc]).strip()
            src=str(row["_original_source_bin"]).strip().upper()
            return exact.get((m,src),matwide.get(m,src))
        working["_scenario_source_bin"]=working.apply(remap,axis=1)

    scenario_events=expand_demand(
        working,
        scenario.demand_volume_multiplier,
        scenario.demand_sampling_mode,
        scenario.random_seed,
    )
    scenario_events["_timestamp"]=build_timestamp(scenario_events)

    nodes={str(r.storage_bin).strip().upper():str(r.bin_node) for r in bm.itertuples()}
    route_cache={}
    def route(bin_):
        b=str(bin_).strip().upper()
        if b in route_cache:return route_cache[b]
        n=nodes.get(b)
        if not n or n not in graph or "PACK::PA2" not in graph:
            route_cache[b]=None;return None
        try:
            path=nx.shortest_path(graph,n,"PACK::PA2",weight="weight")
            dist=float(nx.shortest_path_length(graph,n,"PACK::PA2",weight="weight"))
            route_cache[b]=(dist,path)
        except (nx.NetworkXNoPath,nx.NodeNotFound):
            route_cache[b]=None
        return route_cache[b]

    lane_attrs={}
    for _,_,a in graph.edges(data=True):
        lid=a.get("lane_id")
        if lid: lane_attrs[lid]=a

    total_distance=0.0
    routed=0
    unrouted=0
    changed_events=0
    lane_window={}
    lane_total={}
    event_rows=[]

    for _,r in scenario_events.iterrows():
        src=str(r["_scenario_source_bin"]).strip().upper()
        orig=str(r["_original_source_bin"]).strip().upper()
        if src!=orig:
            changed_events+=1
        rp=route(src)
        if rp is None:
            unrouted+=1
            continue

        dist,path=rp
        routed+=1
        total_distance+=dist
        ts=r["_timestamp"]
        win="UNKNOWN" if pd.isna(ts) else ts.floor(f"{window_minutes}min").isoformat()

        traversed=0
        for lft,rgt in zip(path,path[1:]):
            a=graph.get_edge_data(lft,rgt) or {}
            if a.get("lane_type")=="BIN_ACCESS":
                continue
            lid=a.get("lane_id",f"{lft}->{rgt}")
            lane_total[lid]=lane_total.get(lid,0)+1
            lane_window[(win,lid)]=lane_window.get((win,lid),0)+1
            traversed+=1

        event_rows.append({
            "scenario_event_id":int(r["_scenario_event_id"]),
            "scenario_source":r["_scenario_source"],
            "material":str(r[mc]).strip() if mc else "",
            "original_bin":orig,
            "scenario_bin":src,
            "changed":src!=orig,
            "distance_ft":round(dist,3),
            "time_window":win,
            "lane_count":traversed,
        })

    travel_seconds=total_distance/scenario.walking_speed_ft_per_sec if scenario.walking_speed_ft_per_sec>0 else 0
    handling=routed*(scenario.pick_handling_seconds+scenario.confirmation_seconds)
    work_seconds=travel_seconds+handling
    pph=routed/(work_seconds/3600) if work_seconds else 0

    lane_window_df=pd.DataFrame([
        {"time_window":w,"lane_id":lid,"lane_type":lane_attrs.get(lid,{}).get("lane_type",""),
         "zone":lane_attrs.get(lid,{}).get("zone",""),"traversals":cnt}
        for (w,lid),cnt in lane_window.items()
    ])

    peak_lane=""
    peak_count=0
    if len(lane_window_df):
        peak=lane_window_df.sort_values("traversals",ascending=False).iloc[0]
        peak_lane=str(peak["lane_id"])
        peak_count=int(peak["traversals"])

    lane_total_df=pd.DataFrame([
        {"lane_id":lid,"lane_type":lane_attrs.get(lid,{}).get("lane_type",""),
         "zone":lane_attrs.get(lid,{}).get("zone",""),"traversals":cnt}
        for lid,cnt in lane_total.items()
    ])

    summary={
        "scenario_name":scenario.name,
        "demand_multiplier":scenario.demand_volume_multiplier,
        "slotting_moves":len(moves),
        "baseline_events":len(events),
        "scenario_events":len(scenario_events),
        "changed_events":changed_events,
        "routed_events":routed,
        "unrouted_events":unrouted,
        "total_distance_ft":round(total_distance,2),
        "average_distance_per_pick_ft":round(total_distance/routed if routed else 0,2),
        "total_travel_seconds":round(travel_seconds,2),
        "total_work_seconds":round(work_seconds,2),
        "picks_per_labor_hour":round(pph,2),
        "peak_lane":peak_lane,
        "peak_lane_traversals_per_window":peak_count,
        "window_minutes":window_minutes,
        "physical_model_status":scenario.physical_model_status,
    }

    return summary,pd.DataFrame(event_rows),lane_total_df,lane_window_df


def score_comparison(comp, travel_weight=0.55, congestion_weight=0.35, move_weight=0.10):
    df=comp.copy()
    base=df.loc[df["scenario_name"]=="Baseline"].iloc[0]

    base_avg=float(base["average_distance_per_pick_ft"])
    base_peak=max(float(base["peak_lane_traversals_per_window"]),1.0)

    df["travel_improvement_pct"]=(base_avg-df["average_distance_per_pick_ft"])/base_avg*100
    df["peak_lane_change_pct"]=(df["peak_lane_traversals_per_window"]-base_peak)/base_peak*100

    max_moves=max(float(df["slotting_moves"].max()),1.0)
    df["move_penalty_pct"]=df["slotting_moves"]/max_moves*100

    # Higher score is better.
    df["scenario_score"]=(
        50
        + travel_weight*df["travel_improvement_pct"]
        - congestion_weight*df["peak_lane_change_pct"]
        - move_weight*df["move_penalty_pct"]
    )

    df["scenario_score"]=df["scenario_score"].round(2)
    df["travel_improvement_pct"]=df["travel_improvement_pct"].round(2)
    df["peak_lane_change_pct"]=df["peak_lane_change_pct"].round(2)
    df["move_penalty_pct"]=df["move_penalty_pct"].round(2)
    return df
