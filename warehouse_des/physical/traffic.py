from collections import defaultdict, deque
import re
from warehouse_des.control_points import CONTROL_TYPES, VEHICLE_MODES
from warehouse_des.core import Resource
from warehouse_des.physical.aisle_approach import compile_aisle_approaches
from warehouse_des.physical.following import Following
from warehouse_des.physical.occupancy import EXCLUSIVE, required_clearance_ft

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
        self.capacity_owners=defaultdict(set)
        self.segment_motion={}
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
            rule=str(cp.get("rule_type") or cp.get("type") or "stop").lower()
            if nid in network.nodes and cp.get("enabled") is not False and rule in CONTROL_TYPES:
                if nid in self.control_points:
                    raise ValueError(f"Conflicting traffic control points at travel node {nid}")
                self.control_points[nid]=dict(cp)
        self.control_activations=defaultdict(int)
        self.policy_wait_minutes=defaultdict(float)
        self.policy_events=defaultdict(int)
        self.following = Following(self)
        self.aisle_approaches, self.aisle_approach_errors = compile_aisle_approaches(self)
        self.protected_aisles = {entry["group"] for entry in self.aisle_approaches.values()}
        self.staged_junctions = {}
        self.staged_aisles = {}
        self.parking_connections = {}
        for entry in self.aisle_approaches.values():
            node = entry["node"]
            if node not in self.jr:
                self.jr[node] = Resource(env, 1, "JUNCTION::" + node)

    def control_point_snapshot(self):
        return [
            {**point, "activation_count":self.control_activations.get(point.get("id") or node,0),
             "stop_dwell_seconds":self.policy_wait_minutes.get("STOP::"+str(point.get("id") or node),0)*60}
            for node, point in self.control_points.items()
        ]
    def penalty(self,eid,e):
        return int(getattr(self.er[eid],"users",0))*float(self.cfg.get("routing_occupancy_penalty_ft",60))

    def register_parking_connection(self, eid, junction):
        self.parking_connections[eid] = junction
        if junction not in self.jr:
            self.jr[junction] = Resource(self.env, 1, "JUNCTION::" + junction)

    def aisle_admissions(self, edges, mode):
        """Find the last safe place to queue before taking a direction lock."""
        admissions = {}
        first_on_path = {}
        if mode not in VEHICLE_MODES or not self.following.edges:
            return admissions
        for index, eid in enumerate(edges):
            corridor = self.following.edges.get(eid)
            if corridor:
                first_on_path.setdefault(corridor.path_id, max(0, index - 1))
            group = self.net.edges[eid].control_group
            if not group:
                continue
            approach = self.following.edges.get(edges[index - 1]) if index else None
            if approach:
                # The vehicle will still hold the corridor and exit junction
                # when its front reaches this aisle. Admit it before the feeder
                # can preclaim the direction, even if the path has routing splits.
                admissions[first_on_path[approach.path_id]] = (group, eid, approach.path_id)
            first_on_path.clear()
        return admissions

    def reserve_aisle_admission(self, worker, admission, node):
        group, entry_edge, path = admission
        req, wait = yield from self.acquire_control(
            worker, group, entry_node=node, entry_edge=entry_edge, admission_path=path)
        self.staged_aisles[worker.id] = (group, req)
        return wait

    def edge(self,worker,eid,mode,speed,from_node=None,to_node=None,duration_sec=None, *, loaded=None,next_eid=None):
        edge = self.net.edges[eid]
        staging = self.aisle_approaches.get(eid) if mode == "forklift" and next_eid else None
        hold = None
        staged_wait = 0
        if staging and self.net.edges[next_eid].control_group == staging["group"]:
            node = staging["node"]
            hold = self.staged_junctions.pop(worker.id, None)
            if hold is None:
                req = yield self.jr[node].request()
                self.junction_owner[node] = worker.id
                hold = node, req
            req, staged_wait = yield from self.acquire_control(
                worker, staging["group"], entry_node=node, entry_edge=next_eid, holding_path=staging["path"])
            self.staged_aisles[worker.id] = (staging["group"], req)
        stage_at_destination = mode == "forklift" and next_eid in self.aisle_approaches
        corridor = self.following.edges.get(eid)
        if corridor:
            source, target = from_node or edge.a, to_node or edge.b
            point = self.control_points.get(target)
            if point and (point.get("rule_type", "stop") != "stop"
                          or point.get("allowed_modes") and mode not in point["allowed_modes"]):
                point = None
            return (yield from self.following.travel(worker, edge, mode, speed, source, target, loaded, point))
        retains_junction = mode in VEHICLE_MODES and next_eid in self.following.edges
        if retains_junction:
            yield from self.following.preclaim_entrance(worker, next_eid, to_node, from_node)
        result = yield from self._legacy_edge(worker,eid,mode,speed,from_node,to_node,duration_sec,
                                              loaded=loaded, retain_junction=retains_junction,
                                              stage_at_destination=stage_at_destination,
                                              parking_approach=next_eid if self.parking_connections.get(next_eid) == to_node
                                              else None)
        if hold:
            self.following._release(hold)
        if worker.id in self.following.tails:
            self.following.advance_egress(worker.id,edge.distance_ft)
        return result[0], result[1] + staged_wait

    def _legacy_edge(self,worker,eid,mode,speed,from_node=None,to_node=None,duration_sec=None, *,
                     loaded=None, retain_junction=False, stage_at_destination=False, parking_approach=None):
        e=self.net.edges[eid]
        mode=str(mode or '').lower()
        vehicle_mode=mode in VEHICLE_MODES
        parking_junction = self.parking_connections.get(eid)
        junction = parking_junction or to_node
        parking_event = {"parking_id": eid.removeprefix("PARKING::")} if parking_junction else {}
        approach_wait = ({"parking_approach_id": parking_approach.removeprefix("PARKING::")}
                         if parking_approach else {})
        total_wait=0.0
        seg_req=junction_req=None
        seg_key=self.segment_key.get(eid)
        cp=self.control_points.get(str(to_node)) if vehicle_mode and e.distance_ft>0 else None
        ptype=str((cp or {}).get("rule_type") or (cp or {}).get("type") or "stop").lower()
        if cp and (ptype not in CONTROL_TYPES or (cp.get("allowed_modes") and mode not in cp["allowed_modes"])):
            cp=None
        # Real-world collision gate: forklifts reserve the physical segment in
        # either direction, and reserve the destination junction before moving.
        if vehicle_mode and seg_key in self.sr:
            sr=self.sr[seg_key]; st=self.env.now
            occupied=int(getattr(sr,"users",0)); queued=len(getattr(sr,"queue",[]))
            if occupied or queued:
                self.segment_waiters[seg_key].append(worker.id)
                leader=self.segment_motion.get(seg_key, {})
                occupancy=e.occupancy or {"authored":EXCLUSIVE,"compiled":EXCLUSIVE,"enforced":EXCLUSIVE,"errors":[]}
                profiles=self.cfg.get("physical_profiles", {})
                profile = profiles.get(self.cfg.get("profile_by_mode", {}).get(mode, mode)) or {}
                minimum = max(self.min_separation_ft, profile.get("minimum_clearance_ft") or 0)
                override = occupancy.get("policy", {}).get("clearance_ft")
                if isinstance(override, (int, float)):
                    minimum = max(minimum, override)
                required = required_clearance_ft(minimum, min(speed, e.speed_limit_ft_s or speed),
                    profile.get("response_delay_s"), profile.get("service_decel_ft_s2"))
                follower_front = profile.get("loaded_front_ft" if loaded else "front_overhang_ft") if loaded is not None and not profile.get("errors") else None
                self.emit("SEGMENT_WAIT_BEGIN",blocking_rule="Exclusive physical segment",minimum_separation_ft=self.min_separation_ft,
                          segment_length_ft=e.distance_ft,from_node=from_node,to_node=to_node,leader_motion=dict(leader),
                          occupancy=occupancy,physical_profile=profile,required_clearance_ft=required,follower_front_ft=follower_front,
                          worker_id=worker.id,segment_id=seg_key,edge_id=eid,wait_node=from_node,queue_position=queued+1,current_owner=self.segment_owner.get(seg_key))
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
            self.emit("SEGMENT_GRANTED",from_node=from_node,to_node=to_node,segment_length_ft=e.distance_ft,worker_id=worker.id,segment_id=seg_key,edge_id=eid,wait_node=from_node,wait_min=sw,current_owner=worker.id)
        staged = self.staged_junctions.pop(worker.id, None) if parking_junction else None
        if staged:
            staged_node, junction_req = staged
            if staged_node != junction:
                raise RuntimeError(f"Unexpected held junction {staged_node} for parking connection {eid}")
        elif (vehicle_mode or parking_junction or parking_approach) and junction in self.jr:
            jr=self.jr[junction]; st=self.env.now
            occupied=int(getattr(jr,"users",0)); queued=len(getattr(jr,"queue",[]))
            if occupied or queued:
                self.junction_waiters[junction].append(worker.id)
                self.emit("JUNCTION_WAIT_BEGIN",blocking_rule="Parking access junction reservation" if parking_junction or parking_approach else "Destination junction reservation",minimum_separation_ft=self.min_separation_ft,segment_id=seg_key,to_node=to_node,segment_length_ft=e.distance_ft,worker_id=worker.id,node_id=junction,edge_id=eid,wait_node=from_node,queue_position=queued+1,current_owner=self.junction_owner.get(junction),**parking_event,**approach_wait)
            else:
                self.junction_owner[junction]=worker.id
            junction_req=yield jr.request(); jw=self.env.now-st; total_wait+=jw
            if jw>0 and self.junction_waiters[junction]:
                if self.junction_waiters[junction][0]==worker.id:self.junction_waiters[junction].popleft()
                else:
                    try:self.junction_waiters[junction].remove(worker.id)
                    except ValueError:pass
            self.junction_owner[junction]=worker.id
            if jw>0:
                self.conflicts+=1; self.blocked["JUNCTION::"+junction]+=jw
                self.emit("JUNCTION_WAIT",worker_id=worker.id,node_id=junction,edge_id=eid,wait_min=jw,wait_node=from_node)
            self.emit("JUNCTION_GRANTED",worker_id=worker.id,node_id=junction,edge_id=eid,wait_node=from_node,wait_min=jw,current_owner=worker.id)
        r=self.er[eid];st=self.env.now
        if r.users>=r.capacity or r.queue:
            self.emit("EDGE_WAIT_BEGIN",worker_id=worker.id,blocking_rule="Directed edge capacity",
                      resource=eid,wait_node=from_node,current_owners=sorted(self.capacity_owners[("edge",eid)]))
        else:
            self.capacity_owners[("edge",eid)].add(worker.id)
        req=yield r.request();wait=self.env.now-st; total_wait+=wait
        self.capacity_owners[("edge",eid)].add(worker.id)
        if wait>0:self.conflicts+=1;self.blocked[eid]+=wait;self.emit("TRAFFIC_BLOCKED",worker_id=worker.id,edge_id=eid,wait_min=wait,wait_node=from_node)
        occ=int(getattr(r,"users",0));self.edge_peak[eid]=max(self.edge_peak[eid],occ)
        v=min(speed,e.speed_limit_ft_s) if e.speed_limit_ft_s else speed
        control_event=None
        cp_speed=0.0
        if cp:
            cp_mph=float(cp.get("approach_speed_mph",self.policies.get("approach_speed_mph",0)) or 0)
            cp_speed=cp_mph*1.46667
            if cp_speed>0:v=min(v,cp_speed)
        base_sec=float(duration_sec) if duration_sec is not None else e.distance_ft/max(.01,v)
        if cp_speed>0:
            # Motion planning can provide a faster duration based on aisle geometry.
            base_sec=max(base_sec,e.distance_ft/max(.01,v))
        sec=base_sec*(1+max(0,occ-1)*float(self.cfg.get("within_capacity_slowdown",.12)))
        if cp:
            control_event={"worker_id":worker.id,"control_point_id":cp.get("id"),"node_id":to_node,
                           "rule_type":ptype,"job_id":getattr(worker,"current_job_id",None)}
            self.control_activations[cp.get("id") or to_node]+=1
            self.emit("TRAFFIC_CONTROL_APPROACH",**control_event,right_of_way=cp.get("right_of_way"),
                      approach_speed_mph=cp_mph,duration_sec=sec)
        if seg_req is not None:
            profile = (self.cfg.get("physical_profiles") or {}).get(self.cfg.get("profile_by_mode", {}).get(mode, mode)) or {}
            rear = profile.get("loaded_rear_ft" if loaded else "rear_overhang_ft") if loaded is not None and not profile.get("errors") else None
            self.segment_motion[seg_key]={"owner":worker.id,"rear_ft":rear,"from_node":from_node,"to_node":to_node,
                "start_min":self.env.now,"end_min":self.env.now+sec/60,"length_ft":e.distance_ft}
        self.emit("EDGE_ENTER",worker_id=worker.id,edge_id=eid,segment_id=seg_key,from_node=from_node,to_node=to_node,occupancy=occ,duration_sec=sec,start_min=self.env.now,end_min=self.env.now+sec/60.0,**parking_event,**approach_wait)
        yield self.env.timeout(sec/60)
        if control_event and ptype=="stop":
            stop_s=max(0.0,float(cp.get("stop_seconds",self.default_stop_seconds) or 0))
            if stop_s>0:
                # Retain the existing arrival reservations while stopped at the node.
                self.emit("TRAFFIC_CONTROL_STOP_BEGIN",**control_event,stop_seconds=stop_s)
                yield self.env.timeout(stop_s/60.0)
                self.policy_wait_minutes["STOP::"+str(cp.get("id") or to_node)]+=stop_s/60.0
                self.policy_events[ptype]+=1
                self.emit("TRAFFIC_CONTROL_STOP_COMPLETE",**control_event,stop_seconds=stop_s)
        self.capacity_owners[("edge",eid)].discard(worker.id)
        r.release(req)
        if junction_req is not None and (stage_at_destination or parking_approach):
            self.staged_junctions[worker.id] = (to_node, junction_req)
        elif junction_req is not None and retain_junction:
            self.following.entrances[worker.id] = (to_node, junction_req)
        elif junction_req is not None and not parking_junction:
            self._release_junction(junction, worker.id, junction_req)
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
            self.segment_motion.pop(seg_key,None)
            self.emit("SEGMENT_RELEASED",worker_id=worker.id,segment_id=seg_key,edge_id=eid)
            self.sr[seg_key].release(seg_req)
        if junction_req is not None and parking_junction:
            self._release_junction(junction, worker.id, junction_req)
        self.emit("EDGE_EXIT",worker_id=worker.id,edge_id=eid,segment_id=seg_key,from_node=from_node,to_node=to_node)
        return sec,total_wait

    def _release_junction(self, node, worker_id, request):
        if self.junction_owner.get(node) == worker_id:
            if self.junction_waiters[node]:
                self.junction_owner[node] = self.junction_waiters[node][0]
            else:
                self.junction_owner.pop(node, None)
        self.jr[node].release(request)

    def acquire_control(self,worker,group,entry_node=None,entry_edge=None, *, holding_path=None, admission_path=None):
        if not group or group not in self.gr:return None,0.0
        r=self.gr[group];st=self.env.now
        staged = self.staged_aisles.get(worker.id)
        if staged and staged[0] == group:
            self.staged_aisles.pop(worker.id)
            self.emit("CONTROL_AISLE_ENTER", worker_id=worker.id, control_group=group,
                      occupancy=r.users, entry_node=entry_node, entry_edge=entry_edge)
            return staged[1], 0.0
        owner=self.control_owner.get(group)
        occupied=int(getattr(r,"users",0))
        queued=len(getattr(r,"queue",[]))
        self.emit("CONTROL_AISLE_REQUEST",worker_id=worker.id,control_group=group,occupancy=occupied,queue_length=queued,entry_node=entry_node,entry_edge=entry_edge,current_owner=owner)
        # Emit the wait immediately at the aisle mouth.  The older
        # CONTROL_AISLE_WAIT event is retained as the completed wait duration.
        # Resource.queue is FIFO, matching the real entrance queue behavior.
        if occupied >= int(getattr(r,"capacity",1)) or queued > 0:
            aisle_number = re.search(r"::A0*(\d+)(?:$|:)", group)
            aisle_name = f"Picking aisle {aisle_number[1]}" if aisle_number else "Controlled picking aisle"
            self.emit("AISLE_WAIT_BEGIN",worker_id=worker.id,control_group=group,entry_node=entry_node,entry_edge=entry_edge,
                      current_owner=owner,queue_position=queued+1,aisle_name=aisle_name,holding_path=holding_path,
                      admission_path=admission_path)
        req=yield r.request();wait=self.env.now-st
        if wait>0:
            self.conflicts+=1;self.blocked["CONTROL::"+group]+=wait
            self.emit("CONTROL_AISLE_WAIT",worker_id=worker.id,control_group=group,wait_min=wait,entry_node=entry_node,entry_edge=entry_edge)
        self.control_owner[group]=worker.id
        self.emit("AISLE_GRANTED",worker_id=worker.id,control_group=group,entry_node=entry_node,entry_edge=entry_edge,wait_min=wait)
        if not (holding_path or admission_path):
            self.emit("CONTROL_AISLE_ENTER",worker_id=worker.id,control_group=group,occupancy=r.users,entry_node=entry_node,entry_edge=entry_edge)
        return req,wait
    def release_control(self,worker,group,req,clearance_s=0):
        if not group or req is None:return
        if clearance_s>0:yield self.env.timeout(float(clearance_s)/60)
        if self.control_owner.get(group)==worker.id:self.control_owner.pop(group,None)
        self.gr[group].release(req);self.emit("CONTROL_AISLE_EXIT",worker_id=worker.id,control_group=group)

    def node(self,worker,nid,mode):
        if nid not in self.nr:return 0
        r=self.nr[nid];st=self.env.now
        if r.users>=r.capacity or r.queue:
            self.emit("NODE_WAIT_BEGIN",worker_id=worker.id,blocking_rule="Node capacity",resource=nid,
                      wait_node=nid,current_owners=sorted(self.capacity_owners[("node",nid)]))
        else:
            self.capacity_owners[("node",nid)].add(worker.id)
        req=yield r.request();wait=self.env.now-st
        self.capacity_owners[("node",nid)].add(worker.id)
        if wait>0:self.conflicts+=1;self.blocked["NODE::"+nid]+=wait;self.emit("INTERSECTION_WAIT",worker_id=worker.id,node_id=nid,wait_min=wait)
        self.node_peak[nid]=max(self.node_peak[nid],int(getattr(r,"users",0)))
        sec=float(self.net.nodes[nid].metadata.get("crossing_seconds",2))
        yield self.env.timeout(sec/60)
        self.capacity_owners[("node",nid)].discard(worker.id)
        r.release(req)
        return wait
