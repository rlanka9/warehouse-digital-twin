
from dataclasses import dataclass, field, asdict
from heapq import heappop, heappush
from math import hypot

@dataclass(frozen=True)
class LaneNode:
    id: str
    x: float
    y: float
    kind: str="intersection"
    zone: str=""

@dataclass
class Lane:
    id: str
    a: str
    b: str
    width_ft: float=8.0
    speed_ft_s: float=4.0
    capacity: int=2
    direction: str="BOTH"
    kind: str="aisle"
    occupants: list=field(default_factory=list)
    def utilization(self):
        return min(1.0,len(self.occupants)/max(1,self.capacity))

class LaneNetwork:
    def __init__(self):
        self.nodes={}; self.lanes={}; self.adj={}
    def add_node(self,n):
        self.nodes[n.id]=n; self.adj.setdefault(n.id,[])
    def add_lane(self,l):
        a,b=self.nodes[l.a],self.nodes[l.b]
        d=hypot(b.x-a.x,b.y-a.y)
        self.lanes[l.id]=l
        if l.direction in ("BOTH","A_TO_B"): self.adj[l.a].append((l.b,l.id,d))
        if l.direction in ("BOTH","B_TO_A"): self.adj[l.b].append((l.a,l.id,d))
    def enter(self,lane_id,actor_id):
        l=self.lanes[lane_id]
        if actor_id in l.occupants: return True
        if len(l.occupants)>=l.capacity: return False
        l.occupants.append(actor_id); return True
    def leave(self,lane_id,actor_id):
        l=self.lanes[lane_id]
        if actor_id in l.occupants: l.occupants.remove(actor_id)
    def route(self,start,goal,congestion_weight=1.5):
        q=[(0,start)]; dist={start:0}; prev={}
        while q:
            cost,u=heappop(q)
            if u==goal: break
            if cost!=dist.get(u): continue
            for v,lid,length in self.adj.get(u,[]):
                l=self.lanes[lid]
                nc=cost+(length/max(.1,l.speed_ft_s))*(1+congestion_weight*l.utilization())
                if nc<dist.get(v,float("inf")):
                    dist[v]=nc; prev[v]=(u,lid); heappush(q,(nc,v))
        if goal not in dist: return None
        ns=[goal]; ls=[]; cur=goal
        while cur!=start:
            p,lid=prev[cur]; ns.append(p); ls.append(lid); cur=p
        ns.reverse(); ls.reverse()
        distance=sum(hypot(self.nodes[self.lanes[x].b].x-self.nodes[self.lanes[x].a].x,
                           self.nodes[self.lanes[x].b].y-self.nodes[self.lanes[x].a].y) for x in ls)
        return {"nodes":ns,"lanes":ls,"distance_ft":distance,"travel_seconds":dist[goal]}
    def snapshot(self):
        return {"nodes":[asdict(x) for x in self.nodes.values()],
                "lanes":[{**asdict(x),"utilization":x.utilization()} for x in self.lanes.values()]}

def build_pa2_showcase_network():
    n=LaneNetwork()
    pts=[("E_N",150,55,"intersection","E"),("E_S",150,255,"intersection","E"),
         ("W_N",410,55,"intersection","W"),("W_S",410,255,"intersection","W"),
         ("P_N",150,300,"intersection","P"),("P_S",150,565,"intersection","P"),
         ("R_N",430,300,"intersection","R"),("R_S",430,565,"intersection","R"),
         ("X_EW",282,270,"intersection",""),("X_PR",282,575,"intersection",""),
         ("PACK",622,455,"service","PACK"),("SHIP",622,525,"service","SHIPPING"),
         ("REC",775,430,"service","RECEIVING")]
    for p in pts: n.add_node(LaneNode(*p))
    lanes=[("E_MAIN","E_N","E_S",10,4,2,"BOTH","aisle"),
           ("W_MAIN","W_N","W_S",10,4,2,"BOTH","aisle"),
           ("P_MAIN","P_N","P_S",10,4,2,"BOTH","aisle"),
           ("R_MAIN","R_N","R_S",10,4,2,"BOTH","aisle"),
           ("E_X","E_S","X_EW",12,4,3,"BOTH","cross_aisle"),
           ("W_X","X_EW","W_S",12,4,3,"BOTH","cross_aisle"),
           ("P_X","P_S","X_PR",12,4,3,"BOTH","cross_aisle"),
           ("R_X","X_PR","R_S",12,4,3,"BOTH","cross_aisle"),
           ("MID","X_EW","X_PR",12,4,3,"BOTH","cross_aisle"),
           ("PACK_LINK","R_N","PACK",12,4,3,"BOTH","service_lane"),
           ("SHIP_LINK","PACK","SHIP",14,4,4,"BOTH","service_lane"),
           ("REC_LINK","PACK","REC",14,4,4,"BOTH","service_lane")]
    for x in lanes: n.add_lane(Lane(*x))
    return n
