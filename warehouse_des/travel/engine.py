from __future__ import annotations
from .model import TravelProfile
class TravelEngine:
    def __init__(self,env,resources,event_log,context=None): self.env=env; self.resources=resources; self.event_log=event_log; self.context=context or {}
    def _emit(self,entity,event,**extra):
        row={"time":round(self.env.now,6),"entity_id":entity.id,"event":event}; row.update(extra); self.event_log.append(row)
    def _util(self,name):
        r=self.resources.get(name)
        if not r:return 0.0
        cap=max(1,getattr(r,'capacity',1)); raw=getattr(r,'users',0); users=raw if isinstance(raw,(int,float)) else len(raw)
        return min(1.0,users/cap)
    def execute_segment(self,entity,profile:TravelProfile,from_location,to_location,distance_ft,observed=None):
        acquired=[]; request_started=self.env.now
        for rr in profile.resources:
            r=self.resources.get(rr.name)
            if not r:
                if rr.optional: continue
                raise KeyError(f"Required travel resource '{rr.name}' not configured")
            for _ in range(max(1,rr.quantity)):
                req=yield r.request(); acquired.append((rr.name,r,req))
        resource_wait=self.env.now-request_started
        utils=[self._util(n) for n,_,_ in acquired]; avg=sum(utils)/len(utils) if utils else 0.0
        mult=profile.congestion.multiplier(avg)
        base_seconds=distance_ft/profile.speed_ft_per_sec if profile.speed_ft_per_sec>0 else 0.0
        travel_seconds=base_seconds*mult; travel_minutes=travel_seconds/60.0; hours=travel_minutes/60.0
        cost=hours*profile.cost.labor_per_hour+hours*profile.cost.equipment_per_hour+hours*profile.cost.energy_per_hour+profile.cost.fixed_per_move
        self._emit(entity,'TRAVEL_SEGMENT_START',profile=profile.name,movement_type=profile.movement_type,pattern=profile.pattern,from_location=from_location,to_location=to_location,distance_ft=distance_ft,distance_source=profile.distance_source,time_source=profile.time_source,resource_wait_min=round(resource_wait,6),congestion_multiplier=round(mult,4),resources=[x[0] for x in acquired],observed=observed or {})
        yield self.env.timeout(travel_minutes); entity.current_location=to_location
        simulated={'distance_ft':round(distance_ft,3),'travel_seconds':round(travel_seconds,3),'resource_wait_seconds':round(resource_wait*60,3),'operating_cost':round(cost,4)}
        self._emit(entity,'TRAVEL_SEGMENT_END',profile=profile.name,from_location=from_location,to_location=to_location,simulated=simulated,observed=observed or {},variance_seconds=(round(float((observed or {}).get('travel_seconds',0))-travel_seconds,3) if (observed or {}).get('travel_seconds') is not None else None))
        for _,r,req in reversed(acquired): r.release(req)
        return simulated
