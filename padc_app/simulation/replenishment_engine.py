from pathlib import Path
import math
import networkx as nx
import pandas as pd
import yaml

def first_col(df,names):
    return next((c for c in names if c in df.columns),None)

def load_config(path):
    p=yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    c=p.get("replenishment",p)
    return {
        "default_capacity_units":float(c.get("default_capacity_units",500)),
        "storage_type_capacity":{str(k):float(v) for k,v in (c.get("storage_type_capacity",{}) or {}).items()},
        "round_trip_factor":float(c.get("round_trip_factor",2.0)),
        "handling_seconds_per_replenishment":float(c.get("handling_seconds_per_replenishment",90)),
        "initial_fill_counts_as_replenishment":bool(c.get("initial_fill_counts_as_replenishment",False)),
    }

def evaluate_replenishment(ltap_path,graph_path,bin_map_path,moves_path,config_path):
    ltap=pd.read_csv(ltap_path,dtype=str,keep_default_na=False,low_memory=False)
    graph=nx.read_graphml(graph_path)
    bm=pd.read_csv(bin_map_path,dtype=str,keep_default_na=False,low_memory=False)
    moves=pd.read_csv(moves_path,dtype=str,keep_default_na=False,low_memory=False)
    cfg=load_config(config_path)

    mc=first_col(ltap,["MATNR","material"])
    bc=first_col(ltap,["VLPLA","source_bin","storage_bin"])
    qc=first_col(ltap,["VSOLM","NISTA","MENGE","pick_quantity","quantity"])
    if not mc or not bc: raise KeyError("LTAP requires material and source-bin fields.")
    if "source_bin" not in moves.columns:moves["source_bin"]=""
    if not {"material","target_bin"}.issubset(moves.columns):raise KeyError("moves requires material,target_bin")
    for c in ["material","source_bin","target_bin"]:moves[c]=moves[c].astype(str).str.strip()
    moves["source_bin"]=moves["source_bin"].str.upper();moves["target_bin"]=moves["target_bin"].str.upper()

    bm["storage_bin"]=bm["storage_bin"].astype(str).str.strip().str.upper()
    bm["storage_type"]=bm["storage_type"].astype(str).str.strip()
    nodes={r.storage_bin:str(r.bin_node) for r in bm.itertuples()}
    types={r.storage_bin:str(r.storage_type) for r in bm.itertuples()}
    cache={}
    def dist(a,b):
        key=(a,b)
        if key in cache:return cache[key]
        na=nodes.get(a);nb=nodes.get(b)
        if not na or not nb:return None
        try:d=float(nx.shortest_path_length(graph,na,nb,weight="weight"))
        except Exception:d=None
        cache[key]=d;cache[(b,a)]=d
        return d

    work=ltap.copy()
    work["_m"]=work[mc].astype(str).str.strip()
    work["_b"]=work[bc].astype(str).str.strip().str.upper()
    if qc:
        q=pd.to_numeric(work[qc],errors="coerce")
        work["_qty"]=q.where(q.notna()&(q.abs()>0),1.0).abs()
        qty_basis=f"LTAP_FIELD:{qc}"
    else:
        work["_qty"]=1.0;qty_basis="ASSUMED_1_UNIT_PER_PICK"

    rows=[];tot_repl=0;tot_dist=0.0;tot_secs=0.0;tot_picks=0;tot_qty=0.0
    for r in moves.itertuples():
        m=str(r.material);src=str(r.source_bin).upper();tgt=str(r.target_bin).upper()
        sub=work[work["_m"]==m].copy()
        if src:sub=sub[sub["_b"]==src]
        if sub.empty:
            rows.append({"material":m,"source_bin":src,"target_bin":tgt,"status":"NO_HISTORICAL_DEMAND"});continue
        picks=len(sub);qty=float(sub["_qty"].sum())
        reserve=src if src else str(sub["_b"].value_counts().index[0])
        ttype=types.get(tgt,"")
        cap=cfg["storage_type_capacity"].get(ttype,cfg["default_capacity_units"])
        fills=int(math.ceil(qty/cap)) if cap>0 else 0
        repl=fills if cfg["initial_fill_counts_as_replenishment"] else max(fills-1,0)
        one=dist(reserve,tgt)
        travel=None if one is None else repl*one*cfg["round_trip_factor"]
        secs=None if one is None else repl*cfg["handling_seconds_per_replenishment"]
        if travel is not None:
            tot_repl+=repl;tot_dist+=travel;tot_secs+=secs
        tot_picks+=picks;tot_qty+=qty
        rows.append({
            "material":m,"source_bin":src,"target_bin":tgt,"reserve_source_bin":reserve,
            "target_storage_type":ttype,"affected_picks":picks,"historical_demand_qty":round(qty,3),
            "target_capacity_units":cap,"fills_required":fills,"estimated_replenishments":repl,
            "one_way_replenishment_distance_ft":one,
            "estimated_replenishment_travel_ft":travel,
            "estimated_replenishment_handling_seconds":secs,
            "status":"OK" if one is not None else "UNROUTABLE_REPLENISHMENT"
        })
    summary={
        "scenario_moves":len(moves),"affected_historical_picks":tot_picks,
        "historical_demand_qty":round(tot_qty,3),"quantity_basis":qty_basis,
        "estimated_replenishments":tot_repl,
        "estimated_replenishment_travel_ft":round(tot_dist,2),
        "estimated_replenishment_handling_seconds":round(tot_secs,2),
        "config":cfg,
        "assumptions":[
            "Old source bin is treated as provisional reserve source.",
            "Target bin is treated as forward-pick face.",
            "Capacity is configured by storage type, not SKU/bin cube.",
            "No replenishment scheduling, queueing or stockout logic yet."
        ]
    }
    return summary,pd.DataFrame(rows)
