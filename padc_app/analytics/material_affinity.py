from __future__ import annotations
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import json, pandas as pd


def build_material_affinity(events, group_mode="transfer_order", window_minutes=30, minimum_pair_count=2):
    groups=defaultdict(set)
    for e in events:
        if not e.material: continue
        if group_mode=="transfer_order": key=e.transfer_order
        elif group_mode=="picker_window":
            if e.timestamp is None: continue
            key=f"{e.user}|{int(e.timestamp.timestamp()//(window_minutes*60))}"
        else: raise ValueError("group_mode must be transfer_order or picker_window")
        if key: groups[key].add(e.material)
    material_groups=Counter(); pair_groups=Counter(); multi=0
    for mats in groups.values():
        for m in mats: material_groups[m]+=1
        if len(mats)>=2: multi+=1
        for pair in combinations(sorted(mats),2): pair_groups[pair]+=1
    total=len(groups); rows=[]
    for (a,b),count in pair_groups.items():
        if count<minimum_pair_count: continue
        support=count/total if total else 0
        expected=(material_groups[a]/total)*(material_groups[b]/total) if total else 0
        rows.append({"material_a":a,"material_b":b,"co_pick_groups":count,"support_pct":round(support*100,3),
                     "confidence_a_to_b_pct":round(count/material_groups[a]*100,3),
                     "confidence_b_to_a_pct":round(count/material_groups[b]*100,3),
                     "lift":round(support/expected,4) if expected else 0})
    df=pd.DataFrame(rows)
    if not df.empty: df=df.sort_values(["co_pick_groups","lift"],ascending=[False,False]).reset_index(drop=True)
    summary={"group_mode":group_mode,"window_minutes":window_minutes,"groups":total,"multi_material_groups":multi,
             "multi_material_group_pct":round(100*multi/total,2) if total else 0,"affinity_pairs":len(df),
             "warning":"Transfer-order affinity is sparse; use picker_window mode." if group_mode=="transfer_order" and total and multi/total<.10 else ""}
    return df,summary

def export_affinity(df,summary,output_dir):
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    c=out/"material_affinity.csv"; j=out/"material_affinity_summary.json"
    df.to_csv(c,index=False); j.write_text(json.dumps(summary,indent=2),encoding="utf-8")
    return {"affinity":c,"summary":j}
