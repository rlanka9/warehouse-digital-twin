from collections import defaultdict, deque
from warehouse_des.core import Resource

class TrafficManager:
    def __init__(self,env,network,cfg=None,emit=None):
        self.env=env;self.net=network;self.cfg=cfg or {};self.emit=emit or (lambda *a,**k:None)
        self.er={k:Resource(env,max(1,e.capacity),"EDGE::"+k) for k,e in network.edges.items()}
        # Physical collision reservations are keyed by geometry, not directed edge id.
        # A->B and B->A therefore share one forklift segment resource.
        self.segment_key={}
        segment_caps={}
        for eid,e in network.edges.items():
            key="SEG::"+"::".join(sorted((str(e.a),str(e.b))))
            self.segment_key[eid]=key
            segment_caps[key]=1
        self.sr={k:Resource(env,1,k) for k in segment_caps}
        # Junctions are physical conflict points. Reserve them before a forklift
        # traverses an incoming segment so two vehicles never stack/cross there.
        degree=defaultdict(int)
        for e in network.edges.values():
            degree[e.a]+=1; degree[e.b]+=1
        self.jr={nid:Resource(env,1,"JUNCTION::"+nid) for nid,d in degree.items() if d>=3}
        groups={}
        for e in network.edges.values():
            if getattr(e,"control_group",None): groups[e.control_group]=max(1,int(getattr(e,"control_capacity",1)))
        self.gr={k:Resource(env,v,"CONTROL::"+k) for k,v in groups.items()}
        self.nr={k:Resource(env,max(1,n.capacity),"NODE::"+k) for k,n in network.nodes.items() if n.capacity<999}
        self.edge_peak=defaultdict(int);self.node_peak=defaultdict(int);self.blocked=defaultdict(float);self.conflicts=0
        self.control_owner={}
        # Explicit physical ownership telemetry.  Resource.user counts tell us that
        # something is occupied, but not WHICH forklift owns it.  Keep the owner
        # identity so waits are explainable in the live simulation UI.
        self.segment_owner={}
        self.junction_owner={}
        self.segment_waiters=defaultdict(deque)
        self.junction_waiters=defaultdict(deque)
        # Customer-configurable traffic policy layer. Policies are compiled by Designer
        # and enforced here so geometry and operating policy remain separate.
        pol=(self.cfg.get("policies") or {})
        self.policies=pol
        self.min_separation_ft=max(0.0,float(pol.get("minimum_separation_m",0) or 0)*3.28084)
        self.default_stop_seconds=max(0.0,float(pol.get("junction_stop_seconds",0) or 0))
        self.default_approach_speed_ft_s=max(0.0,float(pol.get("approach_speed_mph",0) or 0)*1.46667)
        self.control_points={}
        for cp in (self.cfg.get("control_points") or []):
            nid=str(cp.get("node_id") or '')
            if nid:
                self.control_points[nid]=dict(cp)
        self.policy_wait_minutes=defaultdict(float)
        self.policy_events=defaultdict(int)
    def penalty(self,eid,e):
        return int(getattr(self.er[eid],"users",0))*float(self.cfg.get("routing_occupancy_penalty_ft",60))
    def edge(self,worker,eid,mode,speed,from_node=None,to_node=None,duration_sec=None):
        e=self.net.edges[eid]
        vehicle_mode=str(mode or '').lower() in ("forklift","agv","amr")
        total_wait=0.0
        seg_req=junction_req=None
        seg_key=self.segment_key.get(eid)
        # First-class traffic control point: stop/yield before entering a configured
        # junction or turn.  The control point lives in the Designer model.
        cp=self.control_points.get(str(to_node)) if vehicle_mode else None
        if cp and cp.get("enabled",True):
            ptype=str(cp.get("rule_type") or cp.get("type") or "stop").lower()
            stop_s=max(0.0,float(cp.get("stop_seconds",self.default_stop_seconds) or 0))
            if ptype in ("stop","yield","right_of_way"):
                self.emit("TRAFFIC_CONTROL_APPROACH",worker_id=worker.id,control_point_id=cp.get("id"),node_id=to_node,rule_type=ptype,right_of_way=cp.get("right_of_way"),approach_speed_mph=cp.get("approach_speed_mph",self.policies.get("approach_speed_mph")))
                if stop_s>0:
                    self.emit("TRAFFIC_CONTROL_STOP_BEGIN",worker_id=worker.id,control_point_id=cp.get("id"),node_id=to_node,rule_type=ptype,stop_seconds=stop_s)
                    yield self.env.timeout(stop_s/60.0)
                    self.policy_wait_minutes["STOP::"+str(cp.get("id") or to_node)]+=stop_s/60.0
                    self.policy_events[ptype]+=1
                    self.emit("TRAFFIC_CONTROL_STOP_COMPLETE",worker_id=worker.id,control_point_id=cp.get("id"),node_id=to_node,rule_type=ptype,stop_seconds=stop_s)
        # Real-world collision gate: forklifts reserve the physical segment in
        # either direction, and reserve the destination junction before moving.
        if vehicle_mode and seg_key in self.sr:
            sr=self.sr[seg_key]; st=self.env.now
            occupied=int(getattr(sr,"users",0)); queued=len(getattr(sr,"queue",[]))
            if occupied or queued:
                self.segment_waiters[seg_key].append(worker.id)
                self.emit("SEGMENT_WAIT_BEGIN",worker_id=worker.id,segment_id=seg_key,edge_id=eid,wait_node=from_node,queue_position=queued+1,current_owner=self.segment_owner.get(seg_key))
            else:
                # Resource.request() grants immediately but resumes the process on
                # the next same-time callback. Record ownership before yielding so
                # another same-time requester can see the exact current owner.
                self.segment_owner[seg_key]=worker.id
            seg_req=yield sr.request(); sw=self.env.now-st; total_wait+=sw
            if sw>0 and self.segment_waiters[seg_key]:
                if self.segment_waiters[seg_key][0]==worker.id:self.segment_waiters[seg_key].popleft()
                else:
                    try:self.segment_waiters[seg_key].remove(worker.id)
                    except ValueError:pass
            self.segment_owner[seg_key]=worker.id
            if sw>0:
                self.conflicts+=1; self.blocked[seg_key]+=sw
                self.emit("SEGMENT_WAIT",worker_id=worker.id,segment_id=seg_key,edge_id=eid,wait_min=sw,wait_node=from_node)
            self.emit("SEGMENT_GRANTED",worker_id=worker.id,segment_id=seg_key,edge_id=eid,wait_node=from_node,wait_min=sw,current_owner=worker.id)
        if vehicle_mode and to_node in self.jr:
            jr=self.jr[to_node]; st=self.env.now
            occupied=int(getattr(jr,"users",0)); queued=len(getattr(jr,"queue",[]))
            if occupied or queued:
                self.junction_waiters[to_node].append(worker.id)
                self.emit("JUNCTION_WAIT_BEGIN",worker_id=worker.id,node_id=to_node,edge_id=eid,wait_node=from_node,queue_position=queued+1,current_owner=self.junction_owner.get(to_node))
            else:
                self.junction_owner[to_node]=worker.id
            junction_req=yield jr.request(); jw=self.env.now-st; total_wait+=jw
            if jw>0 and self.junction_waiters[to_node]:
                if self.junction_waiters[to_node][0]==worker.id:self.junction_waiters[to_node].popleft()
                else:
                    try:self.junction_waiters[to_node].remove(worker.id)
                    except ValueError:pass
            self.junction_owner[to_node]=worker.id
            if jw>0:
                self.conflicts+=1; self.blocked["JUNCTION::"+to_node]+=jw
                self.emit("JUNCTION_WAIT",worker_id=worker.id,node_id=to_node,edge_id=eid,wait_min=jw,wait_node=from_node)
            self.emit("JUNCTION_GRANTED",worker_id=worker.id,node_id=to_node,edge_id=eid,wait_node=from_node,wait_min=jw,current_owner=worker.id)
        r=self.er[eid];st=self.env.now;req=yield r.request();wait=self.env.now-st; total_wait+=wait
        if wait>0:self.conflicts+=1;self.blocked[eid]+=wait;self.emit("TRAFFIC_BLOCKED",worker_id=worker.id,edge_id=eid,wait_min=wait,wait_node=from_node)
        occ=int(getattr(r,"users",0));self.edge_peak[eid]=max(self.edge_peak[eid],occ)
        v=min(speed,e.speed_limit_ft_s) if e.speed_limit_ft_s else speed
        if cp:
            cp_mph=float(cp.get("approach_speed_mph",self.policies.get("approach_speed_mph",0)) or 0)
            cp_speed=cp_mph*1.46667
            if cp_speed>0:v=min(v,cp_speed)
        base_sec=float(duration_sec) if duration_sec is not None else e.distance_ft/max(.01,v)
        sec=base_sec*(1+max(0,occ-1)*float(self.cfg.get("within_capacity_slowdown",.12)))
        self.emit("EDGE_ENTER",worker_id=worker.id,edge_id=eid,segment_id=seg_key,from_node=from_node,to_node=to_node,occupancy=occ,duration_sec=sec,start_min=self.env.now,end_min=self.env.now+sec/60.0)
        yield self.env.timeout(sec/60)
        r.release(req)
        if junction_req is not None:
            if self.junction_owner.get(to_node)==worker.id:
                nxt=self.junction_waiters[to_node][0] if self.junction_waiters[to_node] else None
                if nxt:self.junction_owner[to_node]=nxt
                else:self.junction_owner.pop(to_node,None)
            self.jr[to_node].release(junction_req)
        if seg_req is not None:
            # Headway policy: retain the just-traversed physical segment long enough
            # for the lead forklift to open the configured minimum path separation.
            # This is path-based spacing, not Euclidean distance.
            if self.min_separation_ft>0 and vehicle_mode:
                headway_s=self.min_separation_ft/max(.01,v)
                if headway_s>0:
                    self.emit("HEADWAY_CLEARANCE_BEGIN",worker_id=worker.id,segment_id=seg_key,minimum_separation_ft=self.min_separation_ft,clearance_seconds=headway_s)
                    yield self.env.timeout(headway_s/60.0)
                    self.policy_wait_minutes["HEADWAY"]+=headway_s/60.0
                    self.emit("HEADWAY_CLEARANCE_COMPLETE",worker_id=worker.id,segment_id=seg_key,minimum_separation_ft=self.min_separation_ft)
            if self.segment_owner.get(seg_key)==worker.id:
                nxt=self.segment_waiters[seg_key][0] if self.segment_waiters[seg_key] else None
                if nxt:self.segment_owner[seg_key]=nxt
                else:self.segment_owner.pop(seg_key,None)
            self.sr[seg_key].release(seg_req)
        self.emit("EDGE_EXIT",worker_id=worker.id,edge_id=eid,segment_id=seg_key,from_node=from_node,to_node=to_node)
        return sec,total_wait

    def acquire_control(self,worker,group,entry_node=None,entry_edge=None):
        if not group or group not in self.gr:return None,0.0
        r=self.gr[group];st=self.env.now
        owner=self.control_owner.get(group)
        occupied=int(getattr(r,"users",0))
        queued=len(getattr(r,"queue",[]))
        self.emit("CONTROL_AISLE_REQUEST",worker_id=worker.id,control_group=group,occupancy=occupied,queue_length=queued,entry_node=entry_node,entry_edge=entry_edge,current_owner=owner)
        # Emit the wait immediately at the aisle mouth.  The older
        # CONTROL_AISLE_WAIT event is retained as the completed wait duration.
        # Resource.queue is FIFO, matching the real entrance queue behavior.
        if occupied >= int(getattr(r,"capacity",1)) or queued > 0:
            self.emit("AISLE_WAIT_BEGIN",worker_id=worker.id,control_group=group,entry_node=entry_node,entry_edge=entry_edge,current_owner=owner,queue_position=queued+1)
        req=yield r.request();wait=self.env.now-st
        if wait>0:
            self.conflicts+=1;self.blocked["CONTROL::"+group]+=wait
            self.emit("CONTROL_AISLE_WAIT",worker_id=worker.id,control_group=group,wait_min=wait,entry_node=entry_node,entry_edge=entry_edge)
        self.control_owner[group]=worker.id
        self.emit("AISLE_GRANTED",worker_id=worker.id,control_group=group,entry_node=entry_node,entry_edge=entry_edge,wait_min=wait)
        self.emit("CONTROL_AISLE_ENTER",worker_id=worker.id,control_group=group,occupancy=int(getattr(r,"users",0)),entry_node=entry_node,entry_edge=entry_edge)
        return req,wait
    def release_control(self,worker,group,req,clearance_s=0):
        if not group or req is None:return
        if clearance_s>0:yield self.env.timeout(float(clearance_s)/60)
        if self.control_owner.get(group)==worker.id:self.control_owner.pop(group,None)
        self.gr[group].release(req);self.emit("CONTROL_AISLE_EXIT",worker_id=worker.id,control_group=group)

    def node(self,worker,nid,mode):
        if nid not in self.nr:return 0
        r=self.nr[nid];st=self.env.now;req=yield r.request();wait=self.env.now-st
        if wait>0:self.conflicts+=1;self.blocked["NODE::"+nid]+=wait;self.emit("INTERSECTION_WAIT",worker_id=worker.id,node_id=nid,wait_min=wait)
        self.node_peak[nid]=max(self.node_peak[nid],int(getattr(r,"users",0)))
        sec=float(self.net.nodes[nid].metadata.get("crossing_seconds",2))
        yield self.env.timeout(sec/60);r.release(req)
        return wait
