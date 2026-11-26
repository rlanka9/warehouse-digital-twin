from __future__ import annotations
import math
from dataclasses import dataclass

@dataclass(frozen=True)
class MotionProfile:
    cruise_ft_s: float
    accel_ft_s2: float = 2.0
    decel_ft_s2: float = 2.5
    turn_speed_ft_s: float = 2.5
    sharp_turn_deg: float = 35.0


def _angle_deg(a, b, c) -> float:
    """Absolute heading change at b for coordinates a->b->c (0=straight, 180=U-turn)."""
    h1 = math.atan2(b.y-a.y, b.x-a.x)
    h2 = math.atan2(c.y-b.y, c.x-b.x)
    d = abs(math.degrees(h2-h1)) % 360.0
    return 360.0-d if d > 180.0 else d


def run_seconds(distance_ft: float, v_max: float, accel: float, decel: float,
                v_start: float = 0.0, v_end: float = 0.0) -> float:
    """Trapezoidal/triangular motion time allowing non-zero boundary speeds."""
    d=max(0.0,float(distance_ft)); vmax=max(.01,float(v_max)); a=max(.01,float(accel)); b=max(.01,float(decel))
    v0=max(0.0,min(float(v_start),vmax)); v1=max(0.0,min(float(v_end),vmax))
    d_acc=max(0.0,(vmax*vmax-v0*v0)/(2*a))
    d_dec=max(0.0,(vmax*vmax-v1*v1)/(2*b))
    if d >= d_acc+d_dec:
        return max(0.0,(vmax-v0)/a) + (d-d_acc-d_dec)/vmax + max(0.0,(vmax-v1)/b)
    # Distance is too short to reach cruise speed.
    vp2=(2*d*a*b + b*v0*v0 + a*v1*v1)/(a+b)
    vp=max(v0,v1,math.sqrt(max(0.0,vp2)))
    return max(0.0,(vp-v0)/a) + max(0.0,(vp-v1)/b)


def edge_motion_seconds(network, nodes, edges, profile: MotionProfile) -> tuple[list[float], list[dict]]:
    """Return per-edge seconds computed from straight physical runs.

    Graph edges remain intact for resources/playback. Degree-2 geometry nodes do not
    create artificial stops. A new run begins only at a sharp heading change.
    Run time is prorated to member edges, preserving edge occupancy events.
    """
    if not edges:
        return [], []
    breaks=[]
    for i in range(1,len(nodes)-1):
        a=network.nodes[nodes[i-1]]; b=network.nodes[nodes[i]]; c=network.nodes[nodes[i+1]]
        if _angle_deg(a,b,c) >= profile.sharp_turn_deg:
            breaks.append(i)
    # edge ranges [start,end) where break node i means previous run edges end at i.
    bounds=[0]+breaks+[len(edges)]
    out=[0.0]*len(edges); runs=[]
    for ri in range(len(bounds)-1):
        s,e=bounds[ri],bounds[ri+1]
        member=edges[s:e]
        distances=[float(network.edges[x].distance_ft) for x in member]
        total=sum(distances)
        vmax=profile.cruise_ft_s
        for eid in member:
            lim=network.edges[eid].speed_limit_ft_s
            if lim:
                vmax=min(vmax,float(lim))
        v0=0.0 if ri==0 else min(profile.turn_speed_ft_s,vmax)
        v1=0.0 if ri==len(bounds)-2 else min(profile.turn_speed_ft_s,vmax)
        sec=run_seconds(total,vmax,profile.accel_ft_s2,profile.decel_ft_s2,v0,v1)
        for j,d in enumerate(distances,s):
            out[j]=sec*(d/total) if total>0 else 0.0
        runs.append({"edge_start":s,"edge_end":e-1,"distance_ft":total,"seconds":sec,"vmax_ft_s":vmax,"start_speed_ft_s":v0,"end_speed_ft_s":v1})
    return out,runs


def forklift_vertical_seconds(level: int, cfg: dict) -> tuple[float, dict]:
    """Physics-based mast motion + fork cycle. Level 0/1 can be floor-level depending on base height."""
    level=max(0,int(level or 0))
    level_height=max(0.0,float(cfg.get("level_height_ft",3.0)))
    base_height=max(0.0,float(cfg.get("base_pick_height_ft",0.0)))
    height=base_height + level*level_height
    lift=max(.01,float(cfg.get("lift_speed_ft_s",1.0)))
    lower=max(.01,float(cfg.get("lower_speed_ft_s",1.2)))
    cycle=max(0.0,float(cfg.get("fork_cycle_seconds",6.0)))
    sec=height/lift + height/lower + cycle
    return sec,{"height_ft":height,"lift_speed_ft_s":lift,"lower_speed_ft_s":lower,"fork_cycle_seconds":cycle}
