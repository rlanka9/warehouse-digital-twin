from pathlib import Path
import argparse, json, math
import networkx as nx
import pandas as pd

def first_col(df,names):
    return next((c for c in names if c in df.columns),None)

def main():
    p=argparse.ArgumentParser(description="Stage 35A: Rank PA2 slotting opportunities.")
    p.add_argument("--inventory-state",required=True)
    p.add_argument("--ltap",required=True)
    p.add_argument("--lane-graph",required=True)
    p.add_argument("--bin-map",required=True)
    p.add_argument("--output-dir",required=True)
    p.add_argument("--min-source-picks",type=int,default=2)
    p.add_argument("--min-concentration",type=float,default=0.0)
    a=p.parse_args()

    inv=pd.read_csv(a.inventory_state,dtype=str,keep_default_na=False,low_memory=False)
    ltap=pd.read_csv(a.ltap,dtype=str,keep_default_na=False,low_memory=False)
    bm=pd.read_csv(a.bin_map,dtype=str,keep_default_na=False,low_memory=False)
    g=nx.read_graphml(a.lane_graph)

    mc=first_col(ltap,["MATNR","material"])
    bc=first_col(ltap,["VLPLA","source_bin","storage_bin"])
    tc=first_col(ltap,["VLTYP","source_type","storage_type"])
    ibc=first_col(inv,["storage_bin","LGPLA"])
    if not mc or not bc or not ibc:
        raise KeyError("Missing required LTAP/inventory fields.")

    x=ltap.copy()
    x["material_key"]=x[mc].astype(str).str.strip()
    x["source_bin_key"]=x[bc].astype(str).str.strip().str.upper()
    x["source_type_key"]=x[tc].astype(str).str.strip() if tc else ""
    x=x[(x.material_key!="")&(x.source_bin_key!="")]

    by=(x.groupby(["material_key","source_bin_key","source_type_key"],as_index=False)
         .size().rename(columns={"size":"source_bin_picks"}))
    tot=(by.groupby("material_key",as_index=False)
          .agg(material_total_picks=("source_bin_picks","sum")))
    by=by.merge(tot,on="material_key",how="left")
    by["concentration"]=(by.source_bin_picks/by.material_total_picks.replace(0,math.nan)).fillna(0)
    by=by[(by.source_bin_picks>=a.min_source_picks)&(by.concentration>=a.min_concentration)]

    occupied=set(inv[ibc].astype(str).str.strip().str.upper())
    bm["storage_bin"]=bm.storage_bin.astype(str).str.strip().str.upper()
    bm["storage_type"]=bm.storage_type.astype(str).str.strip()
    if "zone" not in bm.columns: bm["zone"]=""
    nodes={r.storage_bin:str(r.bin_node) for r in bm.itertuples()}
    meta={r.storage_bin:{"storage_type":str(r.storage_type),"zone":str(r.zone)} for r in bm.itertuples()}
    empty=bm[~bm.storage_bin.isin(occupied)].copy()
    cache={}

    def dist(bin_):
        b=str(bin_).strip().upper()
        if b in cache:return cache[b]
        n=nodes.get(b)
        if not n or n not in g:
            cache[b]=None;return None
        try: cache[b]=float(nx.shortest_path_length(g,n,"PACK::PA2",weight="weight"))
        except (nx.NetworkXNoPath,nx.NodeNotFound): cache[b]=None
        return cache[b]

    best_cache={}
    def best_target(src,stype):
        key=(src,stype)
        if key in best_cache:return best_cache[key]
        sd=dist(src)
        if sd is None:return None
        cand=empty[empty.storage_bin!=src]
        if stype:cand=cand[cand.storage_type==stype]
        best=None
        for r in cand.itertuples():
            td=dist(r.storage_bin)
            if td is None or td>=sd:continue
            if best is None or td<best["target_distance_ft"]:
                best={"target_bin":r.storage_bin,"target_zone":str(r.zone),
                      "target_distance_ft":td,"savings_per_pick_ft":sd-td}
        best_cache[key]=best
        return best

    rows=[]
    for _,r in by.iterrows():
        m=str(r.material_key);src=str(r.source_bin_key).upper();stype=str(r.source_type_key).strip()
        if not stype:stype=meta.get(src,{}).get("storage_type","")
        sd=dist(src);target=best_target(src,stype)
        if sd is None or not target:continue
        picks=int(r.source_bin_picks);total=int(r.material_total_picks);conc=float(r.concentration)
        saving=picks*target["savings_per_pick_ft"]
        score=saving*(0.5+0.5*conc)
        rows.append({"material":m,"source_bin":src,"target_bin":target["target_bin"],
                     "source_storage_type":stype,"source_zone":meta.get(src,{}).get("zone",""),
                     "target_zone":target["target_zone"],"source_bin_picks":picks,
                     "material_total_picks":total,"concentration":round(conc,4),
                     "source_distance_ft":round(sd,2),"target_distance_ft":round(target["target_distance_ft"],2),
                     "savings_per_pick_ft":round(target["savings_per_pick_ft"],2),
                     "potential_distance_saving_ft":round(saving,2),
                     "opportunity_score":round(score,2)})

    opp=pd.DataFrame(rows)
    if opp.empty:raise ValueError("No slotting opportunities found.")
    opp=opp.sort_values(["opportunity_score","potential_distance_saving_ft"],ascending=False).reset_index(drop=True)
    opp.insert(0,"rank",range(1,len(opp)+1))
    dedup=opp.drop_duplicates("target_bin",keep="first")

    out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True)
    opp.to_csv(out/"slotting_opportunity_ranking.csv",index=False)
    generated={}
    for size in [10,25,50]:
        s=dedup.head(size)
        path=out/f"scenario_top_{size}.csv"
        s[["material","source_bin","target_bin"]].to_csv(path,index=False)
        generated[f"top_{size}"]={"moves":len(s),"historical_source_picks":int(s.source_bin_picks.sum()),
                                  "estimated_distance_saving_ft":round(float(s.potential_distance_saving_ft.sum()),2),
                                  "file":str(path)}
    summary={"opportunities":len(opp),"unique_targets_available":len(dedup),
             "ranking_formula":"potential_distance_saving_ft * (0.5 + 0.5 * source_concentration)",
             "top_opportunity":opp.iloc[0].to_dict(),"generated_scenarios":generated,
             "caveat":"Travel-only ranking; capacity, dimensions, weight, replenishment, ergonomics and compatibility are not yet constraints."}
    (out/"slotting_opportunity_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
