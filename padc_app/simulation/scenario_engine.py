from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import random
import networkx as nx
import pandas as pd
import yaml

@dataclass
class ScenarioDefinition:
    name: str
    description: str
    demand_volume_multiplier: float = 1.0
    demand_sampling_mode: str = "bootstrap"
    random_seed: int = 42
    walking_speed_ft_per_sec: float = 4.0
    pick_handling_seconds: float = 12.0
    confirmation_seconds: float = 4.0
    picker_count: int | None = None
    pack_station_count: int = 5
    physical_model_status: str = "ASSUMED_PRE_VISIT"

    def to_dict(self):
        return asdict(self)

def load_scenario(path):
    payload=yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    s=payload.get("scenario",payload)
    demand=s.get("demand",{}) or {}
    labor=s.get("labor",{}) or {}
    travel=s.get("travel",{}) or {}
    pack=s.get("pack",{}) or {}
    return ScenarioDefinition(
        name=str(s.get("name","Unnamed Scenario")),
        description=str(s.get("description","")),
        demand_volume_multiplier=float(demand.get("volume_multiplier",1.0)),
        demand_sampling_mode=str(demand.get("sampling_mode","bootstrap")),
        random_seed=int(s.get("random_seed",42)),
        walking_speed_ft_per_sec=float(travel.get("walking_speed_ft_per_sec",4.0)),
        pick_handling_seconds=float(travel.get("pick_handling_seconds",12.0)),
        confirmation_seconds=float(travel.get("confirmation_seconds",4.0)),
        picker_count=(int(labor["picker_count"]) if labor.get("picker_count") not in (None,"") else None),
        pack_station_count=int(pack.get("stations",5)),
        physical_model_status=str(s.get("physical_model_status","ASSUMED_PRE_VISIT")),
    )

def first_col(df,names):
    return next((n for n in names if n in df.columns),None)

def expand_demand(events,multiplier,mode="bootstrap",random_seed=42):
    if multiplier<=0: raise ValueError("Demand multiplier must be >0")
    base=len(events); target=int(round(base*multiplier))
    rng=random.Random(random_seed)
    if target==base:
        result=events.copy()
        result["_scenario_source"]="BASELINE"
    elif multiplier<1:
        idx=rng.sample(list(events.index),k=min(target,base))
        result=events.loc[idx].copy().reset_index(drop=True)
        result["_scenario_source"]="DOWNSAMPLED"
    else:
        result=events.copy()
        result["_scenario_source"]="BASELINE"
        extra=target-base
        if extra>0:
            idx=[rng.choice(list(events.index)) for _ in range(extra)]
            add=events.loc[idx].copy().reset_index(drop=True)
            add["_scenario_source"]="SYNTHETIC_BOOTSTRAP"
            result=pd.concat([result,add],ignore_index=True)
    result["_scenario_event_id"]=range(len(result))
    return result

def build_timestamp(frame):
    dc=first_col(frame,["BDATU","QDATU","CONF_DATE","CONFDATE","date","timestamp"])
    tc=first_col(frame,["BZEIT","QZEIT","CONF_TIME","CONFTIME","time"])
    if not dc: return pd.Series(pd.NaT,index=frame.index)
    if dc=="timestamp": return pd.to_datetime(frame[dc],errors="coerce")
    raw=frame[dc].astype(str).str.strip()
    parsed=pd.to_datetime(raw,errors="coerce",format="%Y%m%d")
    if parsed.notna().sum()==0: parsed=pd.to_datetime(raw,errors="coerce")
    if not tc: return parsed
    def nt(v):
        t=str(v or "").strip()
        if not t:return "00:00:00"
        if ":" in t:
            p=(t.split(":")+["00","00"])[:3]
            return ":".join(x.zfill(2) for x in p)
        d="".join(ch for ch in t if ch.isdigit()).zfill(6)[-6:]
        return f"{d[:2]}:{d[2:4]}:{d[4:6]}"
    return pd.to_datetime(parsed.dt.strftime("%Y-%m-%d")+" "+frame[tc].map(nt),errors="coerce")

def evaluate_demand_scenario(ltap_path,lane_graph_path,bin_map_path,scenario,window_minutes=15):
    events=pd.read_csv(ltap_path,dtype=str,keep_default_na=False,low_memory=False)
    graph=nx.read_graphml(lane_graph_path)
    bm=pd.read_csv(bin_map_path,dtype=str,keep_default_na=False,low_memory=False)
    bc=first_col(events,["VLPLA","source_bin","storage_bin"])
    mc=first_col(events,["MATNR","material"])
    if not bc: raise KeyError("LTAP requires VLPLA/source_bin")
    scenario_events=expand_demand(events,scenario.demand_volume_multiplier,scenario.demand_sampling_mode,scenario.random_seed)
    scenario_events["_timestamp"]=build_timestamp(scenario_events)
    nodes={str(r.storage_bin).strip().upper():str(r.bin_node) for r in bm.itertuples()}
    cache={}
    def route(bin_):
        b=str(bin_).strip().upper()
        if b in cache:return cache[b]
        n=nodes.get(b)
        if not n or n not in graph or "PACK::PA2" not in graph:
            cache[b]=None;return None
        try:
            path=nx.shortest_path(graph,n,"PACK::PA2",weight="weight")
            dist=float(nx.shortest_path_length(graph,n,"PACK::PA2",weight="weight"))
            cache[b]=(dist,path)
        except (nx.NetworkXNoPath,nx.NodeNotFound):
            cache[b]=None
        return cache[b]

    lane_attrs={}
    for _,_,a in graph.edges(data=True):
        if a.get("lane_id"): lane_attrs[a["lane_id"]]=a

    total_distance=0.0;routed=0;unrouted=0;lane_win={};lane_tot={};event_rows=[]
    for _,r in scenario_events.iterrows():
        src=str(r[bc]).strip().upper(); rp=route(src)
        if rp is None: unrouted+=1;continue
        dist,path=rp;routed+=1;total_distance+=dist
        ts=r["_timestamp"]
        win="UNKNOWN" if pd.isna(ts) else ts.floor(f"{window_minutes}min").isoformat()
        lanes=0
        for lft,rgt in zip(path,path[1:]):
            a=graph.get_edge_data(lft,rgt) or {}
            if a.get("lane_type")=="BIN_ACCESS": continue
            lid=a.get("lane_id",f"{lft}->{rgt}")
            lane_tot[lid]=lane_tot.get(lid,0)+1
            lane_win[(win,lid)]=lane_win.get((win,lid),0)+1
            lanes+=1
        event_rows.append({
            "scenario_event_id":int(r["_scenario_event_id"]),
            "scenario_source":r["_scenario_source"],
            "material":str(r[mc]).strip() if mc else "",
            "source_bin":src,"distance_ft":round(dist,3),"time_window":win,"lane_count":lanes
        })

    travel_seconds=total_distance/scenario.walking_speed_ft_per_sec if scenario.walking_speed_ft_per_sec>0 else 0
    handling=routed*(scenario.pick_handling_seconds+scenario.confirmation_seconds)
    work=travel_seconds+handling
    pph=routed/(work/3600) if work else 0

    lane_window=pd.DataFrame([
        {"time_window":w,"lane_id":lid,"lane_type":lane_attrs.get(lid,{}).get("lane_type",""),
         "zone":lane_attrs.get(lid,{}).get("zone",""),"traversals":cnt}
        for (w,lid),cnt in lane_win.items()
    ])
    peak_lane="";peak_count=0
    if len(lane_window):
        peak=lane_window.sort_values("traversals",ascending=False).iloc[0]
        peak_lane=str(peak["lane_id"]);peak_count=int(peak["traversals"])

    lane_total=pd.DataFrame([
        {"lane_id":lid,"lane_type":lane_attrs.get(lid,{}).get("lane_type",""),
         "zone":lane_attrs.get(lid,{}).get("zone",""),"traversals":cnt}
        for lid,cnt in lane_tot.items()
    ])

    summary={
        "scenario_name":scenario.name,
        "description":scenario.description,
        "physical_model_status":scenario.physical_model_status,
        "demand_multiplier":scenario.demand_volume_multiplier,
        "baseline_events":len(events),
        "scenario_events":len(scenario_events),
        "routed_events":routed,
        "unrouted_events":unrouted,
        "total_distance_ft":round(total_distance,2),
        "average_distance_per_pick_ft":round(total_distance/routed if routed else 0,2),
        "total_travel_seconds":round(travel_seconds,2),
        "total_work_seconds":round(work,2),
        "picks_per_labor_hour":round(pph,2),
        "peak_lane":peak_lane,
        "peak_lane_traversals_per_window":peak_count,
        "window_minutes":window_minutes,
        "picker_count":scenario.picker_count,
        "pack_station_count":scenario.pack_station_count,
        "assumption_note":"Physical routes, cross-aisles, zone exits and Pick/Pack approach remain provisional until Sep 3 validation."
    }
    return summary,pd.DataFrame(event_rows),lane_total,lane_window
