from collections import Counter
from padc_app.domain.models import ReplayKPI
from padc_app.spatial.travel import TravelModel
class ReplayEngine:
 def __init__(self,bins,cfg): self.idx={(b.storage_type,b.storage_bin):b for b in bins}; self.cfg=cfg; self.t=TravelModel(cfg["travel_model"])
 def replay(self,events,overrides=None):
  overrides=overrides or {}; allowed=set(self.cfg.get("pick_source_types",[])); bt=Counter(); bz=Counter(); dist=0; picks=0; mats=set(); seen=set()
  for e in events:
   if not e.material or not e.source_bin or (allowed and e.source_type not in allowed): continue
   typ,bin=overrides.get(e.material,(e.source_type,e.source_bin)); node=self.idx.get((typ,bin)); dist+=2*self.t.distance_to_pack(node,bin); picks+=1; mats.add(e.material); seen.add((typ,bin)); bt[typ]+=1; bz[(node.zone if node and node.zone else bin[:1] or "?")]+=1
  speed=float(self.cfg["travel_model"].get("walking_speed_ft_per_sec",4)); travel=dist/speed if speed else 0; work=travel+picks*(float(self.cfg["travel_model"].get("pick_handling_seconds",12))+float(self.cfg["travel_model"].get("confirmation_seconds",4)))
  return ReplayKPI(len(events),picks,round(dist,2),round(travel,2),round(work,2),round(dist/picks,2) if picks else 0,round(picks/(work/3600),2) if work else 0,len(mats),len(seen),dict(bt),dict(bz))
