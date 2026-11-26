from collections import Counter,defaultdict
from dataclasses import dataclass,asdict
from padc_app.spatial.travel import TravelModel
@dataclass
class SlottingMove:
 material:str; from_type:str; from_bin:str; to_type:str; to_bin:str; pick_count:int; baseline_distance_ft:float; scenario_distance_ft:float; gross_distance_saved_ft:float; replenishment_penalty_ft:float; net_distance_saved_ft:float
 def to_dict(self): return asdict(self)

def recommend_moves(events,bins,cfg,max_moves=25):
 t=TravelModel(cfg["travel_model"]); o=cfg.get("slotting",{}); allowed=set(o.get("allowed_source_types",[])); targets=set(o.get("eligible_target_types",[])); demand=Counter(); src=defaultdict(Counter); idx={(b.storage_type,b.storage_bin):b for b in bins}
 for e in events:
  if e.material and e.source_bin and (not allowed or e.source_type in allowed): demand[e.material]+=1; src[e.material][(e.source_type,e.source_bin)]+=1
 candidates=sorted([b for b in bins if b.storage_type in targets and not b.is_blocked and (b.max_weight<=0 or b.occupied_weight<b.max_weight)],key=t.distance_to_pack)
 used=set(); moves=[]; minp=int(o.get("minimum_picks",2)); pen=float(o.get("replenishment_penalty_ft_per_pick",8))
 for mat,count in demand.most_common():
  if count<minp: continue
  (ft,fb),_=src[mat].most_common(1)[0]; base=2*t.distance_to_pack(idx.get((ft,fb)),fb)*count; best=None
  for b in candidates:
   key=(b.storage_type,b.storage_bin)
   if key in used or key==(ft,fb): continue
   scen=2*t.distance_to_pack(b)*count; net=base-scen-pen*count
   if net>0 and (best is None or net>best.net_distance_saved_ft): best=SlottingMove(mat,ft,fb,b.storage_type,b.storage_bin,count,round(base,2),round(scen,2),round(base-scen,2),round(pen*count,2),round(net,2))
  if best: moves.append(best); used.add((best.to_type,best.to_bin))
 moves.sort(key=lambda x:x.net_distance_saved_ft,reverse=True)
 return moves[:max_moves]
def move_overrides(moves): return {m.material:(m.to_type,m.to_bin) for m in moves}
