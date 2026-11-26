from __future__ import annotations
import random, json
from pathlib import Path
from collections import defaultdict
from warehouse_des.core import Environment, Resource
from .model import WarehouseOrder, WorkerState
from .task_pool import TaskPool
from .orchestrator import WarehouseOrchestrator
from .strategies import task_generation, choose_task
from .release import release_time, wave_id_for
from .congestion import SpatialCongestion
from warehouse_des.physical import WarehouseNetwork, TrafficManager, load_network, DerivedWarehouseGeometry, CalibratedWarehouseGeometry, load_spatial_model
from .motion import MotionProfile, edge_motion_seconds, forklift_vertical_seconds

class ConcurrentWarehouseRuntime:
    def __init__(self, cfg):
        self.cfg = cfg
        self.env = Environment()
        self.log = []
        self.log_level = str((cfg.get("logging", {}) or {}).get("level", "playback")).lower()
        self.rng = random.Random(cfg.get("seed", 42))
        self.pool = TaskPool(self.env)
        self.orchestrator = WarehouseOrchestrator(self, self.pool)
        self.congestion = SpatialCongestion(cfg.get("congestion", {}))
        self.orders = {}
        self.tasks = {}
        self.workers = []
        self.transport_only_ids = set()
        self.order_task_counts = defaultdict(int)
        self.order_done_counts = defaultdict(int)
        self.order_completed_at = {}
        self.task_waits = []
        self.travel_cost = 0.0
        self.pick_cost = 0.0
        # Live-simulation state is intentionally separate from DES state.
        # The DES remains event-driven; these projections let a UI animate
        # continuously between significant events.
        self.worker_status = {}
        self.worker_task = {}
        self.active_motion = {}
        self.prepared = False
        self.network = None
        self.traffic = None
        self.route_geometry = None
        self.worker_tour = {}
        self.active_edge = {}
        # Physical controlled-aisle lease is held across travel + pick dwell.
        # A worker releases it only when its route actually leaves that aisle.
        self.worker_control = {}
        self.worker_bin_route_check = {}
        self.physical_mode = str(cfg.get("physical_mode", "legacy")).lower()
        # Bin-level lookup is static for a run; build once rather than per task.
        self.access_levels = defaultdict(list)
        self.access_bins = defaultdict(list)
        self.bin_route_map = {}
        for b in ((cfg.get("task_generation", {}) or {}).get("bin_catalog") or []):
            access = str(b.get("access_node", ""))
            if access:
                self.access_levels[access].append(int(b.get("level", 0) or 0))
                bin_name = str(b.get("bin_name") or b.get("generated_name") or b.get("id") or "").strip()
                if bin_name and bin_name not in self.access_bins[access]:
                    self.access_bins[access].append(bin_name)
                if bin_name:
                    key=bin_name.upper()
                    self.bin_route_map[key]={
                        'bin':bin_name,
                        'authoritative_access_node_id':str(b.get('authoritative_access_node_id') or ''),
                        'executable_access_node_id':access,
                        'physical_aisle_id':str(b.get('physical_aisle_id') or ''),
                        'rack_id':str(b.get('rack_id') or ''),
                        'rack_name':str(b.get('rack_name') or ''),
                        'bay':b.get('bay'),
                        'level':b.get('level'),
                    }
        source = cfg.get("physical_network") or cfg.get("physical_network_path")
        if source:
            self.network = load_network(source, warehouse=cfg.get("warehouse"))
            self.traffic = TrafficManager(self.env, self.network, cfg.get("traffic", {}), self.emit)
            spatial = cfg.get("spatial_model") or cfg.get("spatial_model_path")
            if not spatial and str(cfg.get("warehouse", "")).upper() == "PA2":
                candidate = Path(__file__).resolve().parents[2] / "config" / "spatial" / "pa2_spatial_model.json"
                if candidate.exists(): spatial = str(candidate)
            self.route_geometry = CalibratedWarehouseGeometry(self.network, load_spatial_model(spatial)) if spatial else DerivedWarehouseGeometry(self.network)
        if self.physical_mode == "strict" and not self.network:
            raise ValueError("physical_mode=strict requires a physical_network or physical_network_path")

        cap = cfg.get("resources", {})
        self.equipment = {
            name: Resource(self.env, int(v.get("capacity", 1)), name)
            for name, v in cap.items()
            if name not in ("picker",)
        }

    def emit(self, event, **data):
        # Logging levels preserve runtime state updates while allowing cheaper headless runs.
        level = self.log_level
        should_log = level not in ("off", "none")
        row_data = data
        if level == "summary":
            should_log = event in {
                "ORDER_RELEASED", "ORDER_PICK_COMPLETE", "TASK_CREATED", "TASK_ASSIGNED",
                "TASK_COMPLETE", "RELEASE_COMPLETE", "TRAFFIC_BLOCKED", "BIN_ROUTE_VALIDATED", "BIN_ROUTE_MISMATCH", "CONTROL_AISLE_REQUEST",
                "CONTROL_AISLE_WAIT", "CONTROL_AISLE_ENTER", "CONTROL_AISLE_EXIT", "AISLE_WAIT_BEGIN", "AISLE_GRANTED",
                "ORCHESTRATOR_JOB_QUEUED", "ORCHESTRATOR_JOB_ASSIGNED", "ORCHESTRATOR_JOB_COMPLETE", "ORCHESTRATOR_JOB_FAILED",
                "ORCHESTRATOR_RESOURCE_AVAILABLE", "RESOURCE_EXECUTION_STATE",
                "TRAFFIC_CONTROL_APPROACH", "TRAFFIC_CONTROL_STOP_BEGIN", "TRAFFIC_CONTROL_STOP_COMPLETE",
                "HEADWAY_CLEARANCE_BEGIN", "HEADWAY_CLEARANCE_COMPLETE"
            }
        elif level == "analysis":
            should_log = event not in {"EDGE_ENTER", "EDGE_EXIT"}
            if should_log and ("path_nodes" in data or "path_points" in data):
                row_data = dict(data)
                row_data.pop("path_nodes", None); row_data.pop("path_points", None)
                row_data.pop("path_edges", None)
        if should_log:
            self.log.append({"time_min": round(self.env.now, 6), "event": event, **row_data})

        wid = data.get("worker_id")
        if wid:
            if event == "TASK_ASSIGNED":
                self.worker_task[wid] = data.get("task_id")
                self.worker_status[wid] = "ASSIGNED"
            elif event == "ORCHESTRATOR_JOB_ASSIGNED":
                self.worker_task[wid] = data.get("task_id")
                self.worker_status[wid] = "ASSIGNED"
            elif event == "RESOURCE_EXECUTION_STATE":
                self.worker_status[wid] = str(data.get("execution_state") or self.worker_status.get(wid) or "ASSIGNED").replace("_", " ")
            elif event == "ORCHESTRATOR_JOB_FAILED":
                self.worker_status[wid] = "JOB FAILED"
            elif event == "ORCHESTRATOR_RESOURCE_AVAILABLE":
                if not self.worker_task.get(wid):
                    self.worker_status[wid] = "IDLE"
            elif event == "TRAVEL_BEGIN":
                self.worker_status[wid] = "TRAVELING"
                self.active_motion[wid] = {
                    "from_location": data.get("from_location"),
                    "to_location": data.get("to_location"),
                    "path_nodes": list(data.get("path_nodes") or []),
                    "path_points": list(data.get("path_points") or []),
                    "start_min": float(data.get("start_min", self.env.now)),
                    "estimated_end_min": float(data.get("estimated_end_min", self.env.now)),
                    "distance_ft": float(data.get("distance_ft", 0) or 0),
                }
            elif event == "EDGE_ENTER":
                eid=data.get("edge_id")
                fn=data.get("from_node"); tn=data.get("to_node")
                if self.network and eid in self.network.edges and fn in self.network.nodes and tn in self.network.nodes:
                    a=self.network.nodes[fn]; b=self.network.nodes[tn]
                    self.active_edge[wid]={
                        "edge_id":eid,"from_node":fn,"to_node":tn,
                        "from":{"x":float(a.x),"y":float(a.y)},
                        "to":{"x":float(b.x),"y":float(b.y)},
                        "start_min":float(data.get("start_min",self.env.now)),
                        "end_min":float(data.get("end_min",self.env.now)),
                    }
                self.worker_status[wid] = "TRAVELING"
            elif event == "EDGE_EXIT":
                self.active_edge.pop(wid,None)
            elif event == "CONTROL_AISLE_REQUEST":
                self.worker_status[wid] = "WAITING FOR AISLE"
            elif event == "CONTROL_AISLE_ENTER":
                self.worker_status[wid] = "TRAVELING"
            elif event in ("BIN_ROUTE_VALIDATED", "BIN_ROUTE_MISMATCH"):
                self.worker_bin_route_check[wid] = {
                    "status":"PASS" if event == "BIN_ROUTE_VALIDATED" else "FAIL",
                    "bin":data.get("source_bin"),
                    "authoritative_access_node_id":data.get("authoritative_access_node_id"),
                    "expected_executable_access_node_id":data.get("expected_executable_access_node_id"),
                    "actual_route_destination":data.get("actual_route_destination"),
                    "physical_aisle_id":data.get("physical_aisle_id"),
                    "reason":data.get("reason"),
                }
                if event == "BIN_ROUTE_MISMATCH":
                    self.worker_status[wid] = "BIN ROUTE MISMATCH"
            elif event == "PICK_START":
                self.worker_status[wid] = "PICKING"
            elif event == "DROP_START":
                self.worker_status[wid] = "DROPPING"
            elif event == "DROP_COMPLETE":
                self.worker_status[wid] = "ASSIGNED"
            elif event == "TRANSPORT_ASSIGNED":
                self.worker_status[wid] = "TO LOAD"
                self.worker_task[wid] = data.get("material_id")
            elif event == "MATERIAL_ATTACH":
                self.worker_status[wid] = "CARRYING LOAD"
                self.worker_task[wid] = data.get("material_id")
            elif event == "MATERIAL_DETACH":
                self.worker_status[wid] = "UNLOADING"
            elif event == "TRANSPORT_RELEASED":
                self.worker_status[wid] = "IDLE"
                self.worker_task.pop(wid, None)
            elif event == "TASK_COMPLETE":
                self.worker_status[wid] = "IDLE"
                self.worker_task.pop(wid, None)
                self.worker_tour.pop(wid, None)
                self.worker_bin_route_check.pop(wid, None)
            elif event == "TRAVEL_END":
                self.active_motion.pop(wid, None)

    def _distance(self, a, b):
        dm = self.cfg.get("travel", {}).get("distance_map", {})
        key = f"{a}->{b}"
        if key in dm:
            return float(dm[key])
        reverse = f"{b}->{a}"
        if reverse in dm:
            return float(dm[reverse])
        return float(self.cfg.get("travel", {}).get("default_leg_ft", 120))

    def _travel(self, worker, to_location, actor_type="picker", loaded=False, target_bin=None, target_material=None):
        from_location = worker.location
        travel_cfg=self.cfg.get("travel", {})
        speed_key=f"{actor_type}_speed_ft_per_sec"
        speed = float(travel_cfg.get(speed_key, travel_cfg.get("picker_speed_ft_per_sec", 4.0)))
        motion_cfg=(travel_cfg.get("motion") or {})
        motion_enabled=bool(motion_cfg.get("enabled",False))
        if actor_type == "forklift" and loaded:
            speed *= max(0.05,float(motion_cfg.get("loaded_speed_factor",1.0)))
        if self.network:
            try:
                resolved_from = self.network.resolve_location(from_location, strict=True)
                resolved_to = self.network.resolve_location(to_location, strict=True)
            except (KeyError, ValueError) as exc:
                if self.physical_mode == "strict":
                    raise ValueError(f"Strict physical mode: {exc}") from exc
                resolved_from = resolved_to = None
            if resolved_from and resolved_to:
                penalty = self.traffic.penalty if self.cfg.get("traffic", {}).get("dynamic_routing") else None
                nodes, edges, distance = self.network.shortest_path(resolved_from, resolved_to, actor_type, penalty)
                self.emit("ROUTE_SELECTED", worker_id=worker.id, path_nodes=nodes, path_edges=edges, distance_ft=distance)
                edge_seconds=None; motion_runs=[]
                if motion_enabled and actor_type in ("forklift","agv","amr"):
                    profile=MotionProfile(
                        cruise_ft_s=speed,
                        accel_ft_s2=float(motion_cfg.get(f"{actor_type}_accel_ft_s2",motion_cfg.get("accel_ft_s2",2.0))),
                        decel_ft_s2=float(motion_cfg.get(f"{actor_type}_decel_ft_s2",motion_cfg.get("decel_ft_s2",2.5))),
                        turn_speed_ft_s=float(motion_cfg.get(f"{actor_type}_turn_speed_ft_s",motion_cfg.get("turn_speed_ft_s",2.5))),
                        sharp_turn_deg=float(motion_cfg.get("sharp_turn_deg",35.0)),
                    )
                    edge_seconds,motion_runs=edge_motion_seconds(self.network,nodes,edges,profile)
                    estimated_min=sum(edge_seconds)/60.0
                    self.emit("MOTION_PLAN",worker_id=worker.id,actor_type=actor_type,loaded=bool(loaded),run_count=len(motion_runs),runs=motion_runs)
                else:
                    estimated_min = distance / max(.01, speed) / 60.0
                # The applied designer graph is authoritative for live movement.
                # Never substitute calibrated/schematic route geometry here: that can
                # draw diagonal shortcuts across racks even when DES routing is valid.
                path_points=[]
                for nid in nodes:
                    n=self.network.nodes.get(nid)
                    if n is not None:
                        path_points.append({"x":float(n.x),"y":float(n.y),"node_id":nid})
                self.emit(
                    "TRAVEL_BEGIN", worker_id=worker.id, from_location=from_location,
                    to_location=to_location, path_nodes=nodes, path_points=path_points, distance_ft=distance,
                    start_min=self.env.now, estimated_end_min=self.env.now + estimated_min,
                    physical_network=True, target_bin=target_bin, target_material=target_material
                )
                seconds=blocked=0.0
                lease=self.worker_control.get(worker.id)
                active_group=lease.get("group") if lease else None
                active_req=lease.get("req") if lease else None
                active_clearance=lease.get("clearance",0.0) if lease else 0.0
                for i,eid in enumerate(edges):
                    edge_obj=self.network.edges[eid]; group=getattr(edge_obj,"control_group",None)
                    if group != active_group:
                        # Crossing the physical aisle boundary releases the old aisle.
                        if active_group is not None:
                            yield from self.traffic.release_control(worker,active_group,active_req,active_clearance)
                            self.worker_control.pop(worker.id,None)
                            active_group=active_req=None; active_clearance=0.0
                        # Entering a controlled aisle acquires its single occupancy lease.
                        if group is not None:
                            active_req,gw = yield from self.traffic.acquire_control(worker,group,entry_node=nodes[i],entry_edge=eid); blocked += gw
                            active_group=group; active_clearance=float(getattr(edge_obj,"control_clearance_s",0) or 0)
                            self.worker_control[worker.id]={"group":group,"req":active_req,"clearance":active_clearance}
                    # Hard safety invariant: a forklift cannot physically enter
                    # a controlled aisle edge unless it currently owns that aisle.
                    if group is not None and (active_group != group or active_req is None):
                        raise RuntimeError(f"AISLE_ENTRY_WITHOUT_LOCK worker={worker.id} aisle={group} edge={eid}")
                    planned_sec=edge_seconds[i] if edge_seconds is not None and i < len(edge_seconds) else None
                    sec,wait = yield from self.traffic.edge(worker,eid,actor_type,speed,nodes[i],nodes[i+1],duration_sec=planned_sec)
                    seconds+=sec; blocked+=wait
                    if i < len(edges)-1: blocked += yield from self.traffic.node(worker,nodes[i+1],actor_type)
                # Deliberately retain an aisle lease when the destination is inside
                # the aisle. This keeps capacity=1 active during PICK dwell. The
                # next travel leg releases it when the worker crosses the aisle mouth.
                worker.location=to_location; worker.distance_ft+=distance; worker.travel_minutes+=seconds/60
                c=self.cfg.get("cost",{})
                rate=sum(float(c.get(k,0)) for k in ("picker_labor_per_hour","pick_cart_per_hour","travel_energy_per_hour"))
                cost=seconds/3600*rate; self.travel_cost+=cost
                self.emit("TRAVEL_END",worker_id=worker.id,from_location=from_location,to_location=to_location,
                          distance_ft=distance,blocked_min=blocked,operating_cost=cost,physical_network=True)
                return
        distance = self._distance(from_location, to_location)
        aisle = self.congestion.enter(to_location, actor_type)
        mult, conflict = self.congestion.multiplier(aisle, actor_type)
        seconds = (distance / speed if speed > 0 else 0) * mult + conflict

        labor = float(self.cfg.get("cost", {}).get("picker_labor_per_hour", 0))
        equipment_rate = float(self.cfg.get("cost", {}).get("pick_cart_per_hour", 0))
        energy_rate = float(self.cfg.get("cost", {}).get("travel_energy_per_hour", 0))
        cost = seconds / 3600.0 * (labor + equipment_rate + energy_rate)
        self.travel_cost += cost

        self.emit(
            "TRAVEL_BEGIN", worker_id=worker.id, actor_type=actor_type,
            from_location=from_location, to_location=to_location, path_nodes=[],
            start_min=self.env.now, estimated_end_min=self.env.now + seconds/60.0,
            distance_ft=round(distance, 3), physical_network=False,
            target_bin=target_bin, target_material=target_material
        )
        self.emit(
            "TRAVEL_START", worker_id=worker.id, actor_type=actor_type,
            from_location=from_location, to_location=to_location,
            aisle=aisle, aisle_occupancy=self.congestion.occupancy[aisle],
            distance_ft=round(distance, 3), congestion_multiplier=round(mult, 3),
            conflict_seconds=round(conflict, 3), operating_cost=round(cost, 4)
        )
        yield self.env.timeout(seconds / 60.0)
        self.congestion.leave(aisle, actor_type)
        worker.location = to_location
        worker.distance_ft += distance
        worker.travel_minutes += seconds / 60.0
        self.emit(
            "TRAVEL_END", worker_id=worker.id, actor_type=actor_type,
            from_location=from_location, to_location=to_location,
            aisle=aisle, distance_ft=round(distance, 3)
        )

    def _material_mode_speed(self, mode):
        mode=str(mode or "forklift").lower()
        if mode=="conveyor": return max(0.1,float((self.cfg.get("material_flow") or {}).get("conveyor_speed_ft_s",2.0) or 2.0))
        if mode in ("amr","agv"): return max(0.1,float((self.cfg.get("material_flow") or {}).get("amr_speed_ft_s",4.0) or 4.0))
        if mode in ("walk","picker","cart","manual"): return max(0.1,float((self.cfg.get("travel") or {}).get("picker_speed_ft_per_sec",4.0) or 4.0))
        return max(0.1,float((self.cfg.get("travel") or {}).get("forklift_speed_ft_per_sec",6.0) or 6.0))

    @staticmethod
    def _transport_worker_type(mode):
        mode=str(mode or "forklift").lower()
        if mode in ("agv","amr"): return "amr"
        if mode in ("forklift","lifttruck","lift_truck"): return "forklift"
        if mode in ("walk","picker","manual","cart"): return "picker"
        return mode

    def _carrier_candidates(self, mode):
        worker_type=self._transport_worker_type(mode)
        return [w for w in self.workers if w.worker_type==worker_type and w.transport_available]

    def _resource_transport(self, task, material_id, current, target, mode, stage, stage_index):
        """Move material with an explicitly seized transport resource.

        Material never advances until a carrier is available and physically reaches
        the pickup point.  The material is then attached to that carrier for the
        loaded travel leg and detached only at the destination.
        """
        mode=str(mode or "forklift").lower()
        worker_type=self._transport_worker_type(mode)
        resource=self.equipment.get(worker_type)
        if resource is None:
            raise ValueError(f"Material transport mode '{mode}' requires a configured {worker_type} resource")

        self.emit("MATERIAL_WAIT_FOR_TRANSPORT", material_id=material_id, task_id=task.id,
                  order_ids=task.order_ids, mode=mode, from_location=current, to_location=target,
                  stage_index=stage_index, stage=stage.get("step"), stage_name=stage.get("name"))
        wait_start=self.env.now
        req=yield resource.request()
        carrier=None
        try:
            candidates=self._carrier_candidates(mode)
            if not candidates:
                # A granted shared resource slot must correspond to a free physical
                # carrier.  If it does not, the model is internally inconsistent.
                raise RuntimeError(f"No free {worker_type} carrier found after resource grant")
            carrier=min(candidates, key=lambda w:(w.location != current, w.id))
            carrier.transport_available=False
            self.emit("TRANSPORT_ASSIGNED", worker_id=carrier.id, actor_type=worker_type,
                      material_id=material_id, task_id=task.id, order_ids=task.order_ids,
                      mode=mode, pickup_location=current, drop_location=target,
                      wait_min=round(self.env.now-wait_start,6))

            # Empty positioning leg.  The material remains at `current`.
            if str(carrier.location) != str(current):
                self.emit("TRANSPORT_TO_PICKUP", worker_id=carrier.id, actor_type=worker_type,
                          material_id=material_id, task_id=task.id, to_location=current)
                yield from self._travel(carrier, current, worker_type, loaded=False)

            self.emit("MATERIAL_ATTACH", material_id=material_id, carrier_id=carrier.id,
                      worker_id=carrier.id, task_id=task.id, order_ids=task.order_ids,
                      location=current, mode=mode, stage_index=stage_index,
                      stage=stage.get("step"), stage_name=stage.get("name"))
            self.emit("MATERIAL_MOVE_BEGIN", material_id=material_id, carrier_id=carrier.id,
                      task_id=task.id, order_ids=task.order_ids, stage_index=stage_index,
                      stage=stage.get("step"), stage_name=stage.get("name"), mode=mode,
                      from_location=current, to_location=target, start_min=self.env.now,
                      resource_carried=True)
            yield from self._travel(carrier, target, worker_type, loaded=True)
            self.emit("MATERIAL_MOVE_END", material_id=material_id, carrier_id=carrier.id,
                      task_id=task.id, stage_index=stage_index, stage=stage.get("step"),
                      stage_name=stage.get("name"), location=target, mode=mode,
                      resource_carried=True)
            self.emit("MATERIAL_DETACH", material_id=material_id, carrier_id=carrier.id,
                      worker_id=carrier.id, task_id=task.id, order_ids=task.order_ids,
                      location=target, mode=mode, stage_index=stage_index,
                      stage=stage.get("step"), stage_name=stage.get("name"))
        finally:
            if carrier is not None:
                carrier.transport_available=True
                self.emit("TRANSPORT_RELEASED", worker_id=carrier.id, actor_type=worker_type,
                          material_id=material_id, task_id=task.id, location=carrier.location, mode=mode)
            resource.release(req)

    def _independent_material_transport(self, task, material_id, current, target, mode, stage, stage_index):
        """Move material on a self-propelled network such as conveyor."""
        mode=str(mode or "conveyor").lower()
        path_nodes=[]; distance=0.0
        if self.network and current and target:
            try:
                path_nodes,_,distance=self.network.shortest_path(current,target,mode)
            except Exception as exc:
                if self.physical_mode=="strict":
                    raise ValueError(f"No {mode} route for material {material_id}: {current} -> {target}") from exc
                distance=self._distance(current,target)
        else:
            distance=self._distance(current,target) if str(current)!=str(target) else 0.0
        speed=self._material_mode_speed(mode)
        travel_sec=distance/speed if speed>0 else 0.0
        self.emit("MATERIAL_MOVE_BEGIN", material_id=material_id, task_id=task.id,
                  order_ids=task.order_ids, stage_index=stage_index, stage=stage.get("step"),
                  stage_name=stage.get("name"), mode=mode, from_location=current,
                  to_location=target, path_nodes=path_nodes, distance_ft=round(distance,3),
                  start_min=self.env.now, estimated_end_min=self.env.now+travel_sec/60.0,
                  resource_carried=False)
        if travel_sec>0:
            yield self.env.timeout(travel_sec/60.0)
        self.emit("MATERIAL_MOVE_END", material_id=material_id, task_id=task.id,
                  stage_index=stage_index, stage=stage.get("step"), stage_name=stage.get("name"),
                  location=target, mode=mode, distance_ft=round(distance,3), resource_carried=False)

    def _material_flow_process(self, task, origin):
        flow=self.cfg.get("material_flow") or {}
        stages=list(flow.get("stages") or [])
        if not flow.get("enabled") or not stages:
            for oid in task.order_ids:
                self.emit("ORDER_COMPLETE",order_id=oid,task_id=task.id,material_id=f"LOAD:{task.id}")
            return
        material_id=f"LOAD:{task.id}"
        self.emit("MATERIAL_CREATED",material_id=material_id,task_id=task.id,order_ids=task.order_ids,location=origin)
        current=origin
        previous_stage=None
        independent_modes={"conveyor"}
        for idx,stage in enumerate(stages):
            target=str(stage.get("node_id") or "")
            if not target:
                continue
            # A transport leg is governed by the source zone's output mode.  For
            # the first leg (before a source operational zone exists), the target
            # zone's input mode defines how material arrives.
            if previous_stage is None:
                mode=str(stage.get("input_mode") or "forklift").lower()
            else:
                mode=str(previous_stage.get("output_mode") or stage.get("input_mode") or "forklift").lower()
            if str(current)!=str(target):
                if mode in independent_modes:
                    yield from self._independent_material_transport(task,material_id,current,target,mode,stage,idx)
                else:
                    yield from self._resource_transport(task,material_id,current,target,mode,stage,idx)

            process_sec=max(0.0,float(stage.get("processing_time_s",0) or 0))
            self.emit("MATERIAL_STAGE_START",material_id=material_id,task_id=task.id,order_ids=task.order_ids,
                      stage_index=idx,stage=stage.get("step"),stage_name=stage.get("name"),location=target,
                      role=stage.get("role"),service_seconds=process_sec)
            if process_sec>0:
                yield self.env.timeout(process_sec/60.0)
            self.emit("MATERIAL_STAGE_COMPLETE",material_id=material_id,task_id=task.id,order_ids=task.order_ids,
                      stage_index=idx,stage=stage.get("step"),stage_name=stage.get("name"),location=target,
                      role=stage.get("role"),service_seconds=process_sec)
            current=target
            previous_stage=stage
            if stage.get("terminate"):
                break
        self.emit("MATERIAL_COMPLETE",material_id=material_id,task_id=task.id,order_ids=task.order_ids,location=current)
        for oid in task.order_ids:
            self.emit("ORDER_COMPLETE",order_id=oid,task_id=task.id,material_id=material_id,location=current)

    def _perform_task(self, worker, task):
        task.assigned_at = self.env.now
        self.task_waits.append(task.assigned_at - task.created_at)
        self.emit(
            "TASK_ASSIGNED", worker_id=worker.id, task_id=task.id,
            order_ids=task.order_ids, wave_id=task.wave_id,
            task_wait_min=round(task.assigned_at-task.created_at, 3)
        )

        # Picker and cart are separate resources. Picker identity is persistent;
        # cart is seized for the complete pick task/tour.
        cart_req = None
        cart = self.equipment.get("pick_cart")
        if cart:
            start = self.env.now
            cart_req = yield cart.request()
            self.emit(
                "EQUIPMENT_ACQUIRED", worker_id=worker.id, task_id=task.id,
                equipment="pick_cart", wait_min=round(self.env.now-start, 3)
            )

        stops = list(task.stops)
        if self.cfg.get("picking", {}).get("sequence", "as_listed") == "reverse":
            stops.reverse()
        return_to = self.cfg.get("picking", {}).get("return_to", "STAGE")
        if self.route_geometry:
            locs=[worker.location] + stops + ([return_to] if return_to else [])
            self.worker_tour[worker.id] = {
                "stops": list(stops),
                "return_to": return_to,
                "points": [{"x":x,"y":y} for x,y in self.route_geometry.tour_points(locs)],
            }

        picking_cfg = self.cfg.get("picking", {})
        default_pick_seconds = float(picking_cfg.get("pick_seconds_per_stop", 12))
        pick_seconds_by_level = {str(k):float(v) for k,v in (picking_cfg.get("pick_seconds_by_level") or {}).items()}
        service_time_model = str(picking_cfg.get("service_time_model") or "legacy").lower()
        align_seconds = max(0.0, float(picking_cfg.get("align_seconds", 0) or 0))
        confirm_seconds = max(0.0, float(picking_cfg.get("confirm_seconds", 0) or 0))
        seconds_per_level = max(0.0, float(picking_cfg.get("seconds_per_level", 0) or 0))
        drop_seconds = max(0.0, float(picking_cfg.get("drop_seconds_per_task", 0) or 0))
        picker_labor = float(self.cfg.get("cost", {}).get("picker_labor_per_hour", 0))
        has_load=False
        wm_rows=list((task.attributes or {}).get("wm_rows") or [])
        for i, stop in enumerate(stops):
            self.orchestrator.execution_state(worker, task, "TRAVELING_TO_PICK", stop_index=i, destination=stop)
            wm_row=wm_rows[i] if i < len(wm_rows) else {}
            source_bin=str(wm_row.get("source_bin") or wm_row.get("source_spatial_bin") or "").strip()
            # Robust label fallback for legacy/imported workloads: if row metadata was
            # lost during task materialization, the active rack-access stop still maps
            # to one or more Spatial/WMS bins in the compiled bin catalog.
            if not source_bin:
                candidates=self.access_bins.get(str(stop),[])
                source_bin=str(candidates[0]) if candidates else ""
            material=str(wm_row.get("material") or "")
            # v51.2B.8.9.55 — hard bin→route invariant.  A WMS bin may carry an
            # authoritative Spatial-Master access identity (ACCESS::...) while the
            # executable Designer graph uses a rack-face node (RACK:...).  The
            # compiled bin catalog is the audited translation between them.
            route_rec=self.bin_route_map.get(source_bin.upper()) if source_bin else None
            authoritative=str(wm_row.get("source_access_node_id") or (route_rec or {}).get("authoritative_access_node_id") or "")
            expected_exec=str(wm_row.get("source_executable_access_node_id") or (route_rec or {}).get("executable_access_node_id") or "")
            actual_exec=str(stop)
            catalog_authoritative=str((route_rec or {}).get("authoritative_access_node_id") or "")
            reasons=[]
            validation_enabled=bool(self.bin_route_map) and bool(
                (task.attributes or {}).get("source") == "SAP_WM"
                or wm_row.get("source_access_node_id")
                or wm_row.get("source_executable_access_node_id")
            )
            if validation_enabled:
                if source_bin and route_rec is None:
                    reasons.append("BIN_NOT_IN_COMPILED_CATALOG")
                if expected_exec and expected_exec != actual_exec:
                    reasons.append("ROUTE_DESTINATION_DIFFERS_FROM_BIN_MAPPING")
                if authoritative and catalog_authoritative and authoritative != catalog_authoritative:
                    reasons.append("AUTHORITATIVE_ACCESS_ID_DIFFERS_FROM_BIN_MAPPING")
                if source_bin and not expected_exec:
                    reasons.append("NO_EXECUTABLE_ACCESS_NODE_FOR_BIN")
            event_data={
                "worker_id":worker.id,"task_id":task.id,"stop_index":i,
                "source_bin":source_bin or None,
                "authoritative_access_node_id":authoritative or catalog_authoritative or None,
                "expected_executable_access_node_id":expected_exec or None,
                "actual_route_destination":actual_exec or None,
                "physical_aisle_id":str(wm_row.get("source_physical_aisle_id") or (route_rec or {}).get("physical_aisle_id") or "") or None,
                "rack_id":(route_rec or {}).get("rack_id"),"rack_name":(route_rec or {}).get("rack_name"),
                "bay":(route_rec or {}).get("bay"),"level":(route_rec or {}).get("level"),
            }
            if reasons:
                self.emit("BIN_ROUTE_MISMATCH", reason=";".join(reasons), **event_data)
                raise ValueError(
                    f"BIN_ROUTE_MISMATCH: bin {source_bin or '<unknown>'} expected executable access "
                    f"{expected_exec or '<missing>'}, but task route destination is {actual_exec or '<missing>'}. "
                    f"Authoritative access: {authoritative or catalog_authoritative or '<missing>'}. "
                    f"Reason: {';'.join(reasons)}"
                )
            if validation_enabled:
                self.emit("BIN_ROUTE_VALIDATED", **event_data)
            yield from self._travel(worker, stop, worker.worker_type, loaded=has_load, target_bin=source_bin or None, target_material=material or None)
            # Rack access is a horizontal graph node; bin level contributes handling/service time.
            levels=self.access_levels.get(str(stop),[])
            level=self.rng.choice(levels) if levels else 0
            vertical_meta={}
            if service_time_model == "observed_components":
                # Warehouse time study already captures the additional access time
                # by rack level, so do not add mast-physics time again here.
                level_component=max(0, level-1)*seconds_per_level
                pick_seconds=max(0.0, align_seconds + default_pick_seconds + confirm_seconds + level_component)
                vertical_meta={
                    "service_time_model":"observed_components",
                    "align_seconds":align_seconds,
                    "physical_pick_seconds":default_pick_seconds,
                    "confirm_seconds":confirm_seconds,
                    "level_access_seconds":level_component,
                    "seconds_per_level":seconds_per_level,
                }
            elif worker.worker_type == "forklift" and bool((picking_cfg.get("vertical_motion") or {}).get("enabled",False)):
                vertical_sec,vertical_meta=forklift_vertical_seconds(level,picking_cfg.get("vertical_motion") or {})
                # Physics-based mast time replaces level lookup but retains the base fork/service cycle.
                pick_seconds=max(0.0,default_pick_seconds + vertical_sec)
            else:
                pick_seconds=max(0.0, pick_seconds_by_level.get(str(level), default_pick_seconds))
            self.orchestrator.execution_state(worker, task, "PICKING", stop_index=i, destination=stop, source_bin=source_bin or None)
            self.emit("PICK_START", worker_id=worker.id, task_id=task.id, stop=stop, stop_index=i, bin_level=level, service_seconds=pick_seconds, source_bin=source_bin or None, material=material or None, **vertical_meta)
            yield self.env.timeout(pick_seconds / 60.0)
            worker.pick_minutes += pick_seconds / 60.0
            self.pick_cost += pick_seconds / 3600.0 * picker_labor
            self.emit("PICK_COMPLETE", worker_id=worker.id, task_id=task.id, stop=stop, stop_index=i, bin_level=level, service_seconds=pick_seconds, source_bin=source_bin or None, material=material or None, **vertical_meta)
            has_load=True

        if return_to:
            self.orchestrator.execution_state(worker, task, "TRAVELING_TO_DROP", destination=return_to)
            yield from self._travel(worker, return_to, worker.worker_type, loaded=has_load)
            if drop_seconds > 0:
                self.orchestrator.execution_state(worker, task, "DROPPING", destination=return_to)
                self.emit("DROP_START", worker_id=worker.id, task_id=task.id, location=return_to, service_seconds=drop_seconds)
                yield self.env.timeout(drop_seconds / 60.0)
                worker.pick_minutes += drop_seconds / 60.0
                self.pick_cost += drop_seconds / 3600.0 * picker_labor
                self.emit("DROP_COMPLETE", worker_id=worker.id, task_id=task.id, location=return_to, service_seconds=drop_seconds)

        if cart_req is not None:
            cart.release(cart_req)
            self.emit("EQUIPMENT_RELEASED", worker_id=worker.id, task_id=task.id, equipment="pick_cart")

        lease=self.worker_control.pop(worker.id,None)
        if lease is not None:
            yield from self.traffic.release_control(worker,lease.get("group"),lease.get("req"),lease.get("clearance",0.0))
        task.completed_at = self.env.now
        worker.tasks_completed += 1
        self.emit("TASK_COMPLETE", worker_id=worker.id, task_id=task.id, order_ids=task.order_ids)

        for oid in task.order_ids:
            self.order_done_counts[oid] += 1
            if self.order_done_counts[oid] >= self.order_task_counts[oid]:
                self.order_completed_at[oid] = self.env.now
                self.emit("ORDER_PICK_COMPLETE", order_id=oid)
        # Material/order progression is a separate entity from the picker/forklift.
        # The worker becomes available immediately after drop; the load continues
        # through consolidation/staging/loading in its own DES process.
        self.env.process(self._material_flow_process(task, return_to or worker.location))

    def _worker_loop(self, worker):
        """Resource Executor: execute exactly one orchestrator-owned job at a time.

        Workers never pull directly from the global task pool. They wait for the
        WarehouseOrchestrator to assign a complete job and retain ownership until
        that job reaches COMPLETE or FAILED. Physical traffic waits do not release
        job ownership.
        """
        while True:
            idle_start = self.env.now
            task = yield self.orchestrator.wait_for_assignment(worker)
            worker.idle_minutes += max(0.0, self.env.now - idle_start)
            if task is None:
                return

            vehicle_resource=self.equipment.get(worker.worker_type) if worker.worker_type in ("forklift","amr","agv") else None
            vehicle_req=None
            try:
                if vehicle_resource is not None:
                    vehicle_req=yield vehicle_resource.request()
                    worker.transport_available=False
                    self.emit("RESOURCE_SEIZED",worker_id=worker.id,actor_type=worker.worker_type,resource=worker.worker_type,task_id=task.id)
                self.orchestrator.execution_state(worker, task, "EXECUTING_JOB", stop_count=len(task.stops))
                yield from self._perform_task(worker, task)
            except Exception as exc:
                if vehicle_req is not None:
                    self.emit("RESOURCE_RELEASED",worker_id=worker.id,actor_type=worker.worker_type,resource=worker.worker_type,task_id=task.id)
                    vehicle_resource.release(vehicle_req)
                    worker.transport_available=True
                    vehicle_req=None
                self.orchestrator.fail(worker, task, exc)
                raise

            if vehicle_req is not None:
                self.emit("RESOURCE_RELEASED",worker_id=worker.id,actor_type=worker.worker_type,resource=worker.worker_type,task_id=task.id)
                vehicle_resource.release(vehicle_req)
                worker.transport_available=True
                # Let any already-waiting material transport claim the freed token
                # before the orchestrator makes this executor available for new work.
                yield self.env.timeout(0)
            self.orchestrator.complete(worker, task)

    def _release_group(self, release_min, orders):
        yield self.env.timeout(max(0, release_min - self.env.now))
        mode = self.cfg.get("task_generation", {}).get("mode", "discrete_order")
        batch_size = self.cfg.get("task_generation", {}).get("batch_size", 4)
        tasks = task_generation(orders, mode, batch_size)
        for task in tasks:
            task.created_at = self.env.now
            self.tasks[task.id] = task
            for oid in task.order_ids:
                self.order_task_counts[oid] += 1
            self.pool.put(task)
            self.emit(
                "TASK_CREATED", task_id=task.id, order_ids=task.order_ids,
                stops=task.stops, wave_id=task.wave_id, task_mode=mode
            )
            self.orchestrator.release_job(task, dispatch=False)
        self.orchestrator.dispatch()

    def _release_controller(self, orders):
        grouped = defaultdict(list)
        rcfg = self.cfg.get("release", {"mode": "continuous"})
        for order in orders:
            rt = release_time(order, rcfg)
            order.wave_id = wave_id_for(rt, rcfg)
            grouped[rt].append(order)

        pending = []
        for rt in sorted(grouped):
            group = grouped[rt]
            def proc(rt=rt, group=group):
                yield self.env.timeout(max(0, rt - self.env.now))
                for o in group:
                    self.emit("ORDER_RELEASED", order_id=o.id, wave_id=o.wave_id, stops=o.stops)
                mode = self.cfg.get("task_generation", {}).get("mode", "discrete_order")
                batch_size = self.cfg.get("task_generation", {}).get("batch_size", 4)
                tasks = task_generation(group, mode, batch_size)
                for task in tasks:
                    task.created_at = self.env.now
                    task.wave_id = group[0].wave_id if group else None
                    self.tasks[task.id] = task
                    for oid in task.order_ids:
                        self.order_task_counts[oid] += 1
                    self.pool.put(task)
                    self.emit(
                        "TASK_CREATED", task_id=task.id, order_ids=task.order_ids,
                        stops=task.stops, wave_id=task.wave_id, task_mode=mode
                    )
                    self.orchestrator.release_job(task, dispatch=False)
                self.orchestrator.dispatch()
            pending.append(self.env.process(proc()))

        last_release = max(grouped) if grouped else 0
        yield self.env.timeout(max(0, last_release - self.env.now))
        # Release events at same timestamp are already queued before this continuation.
        yield self.env.timeout(0.000001)
        self.pool.close()
        self.orchestrator.close()
        self.emit("RELEASE_COMPLETE")

    def _validate_locations(self, orders):
        if self.network and self.physical_mode == "strict":
            locations=[self.cfg.get("picking", {}).get("start_location", "DISPATCH")]
            ret=self.cfg.get("picking", {}).get("return_to", "STAGE")
            if ret: locations.append(ret)
            for o in orders: locations.extend(o.stops)
            check=self.network.validate_locations(locations)
            if not check["valid"]:
                detail=[]
                if check["missing"]: detail.append("missing=" + ", ".join(check["missing"][:20]))
                if check["ambiguous"]: detail.append("ambiguous=" + ", ".join(check["ambiguous"][:20]))
                raise ValueError("Strict physical validation failed: " + "; ".join(detail))

    def prepare(self, orders):
        if self.prepared:
            return
        self.orders = {o.id: o for o in orders}
        self._validate_locations(orders)
        pcfg=self.cfg.get("picking", {})
        actor_type=str(pcfg.get("actor_type", "picker")).lower()
        default_count=int(self.cfg.get("resources", {}).get(actor_type, {}).get("capacity", 1))
        worker_count=max(1,int(pcfg.get("worker_count", default_count)))
        start_loc = pcfg.get("start_location", "DISPATCH")
        prefix=actor_type.upper()
        for i in range(worker_count):
            w = WorkerState(id=f"{prefix}-{i+1:03d}", worker_type=actor_type, location=start_loc)
            self.workers.append(w)
            self.worker_status[w.id] = "IDLE"
            self.orchestrator.register_worker(w)
            self.env.process(self._worker_loop(w))

        # If the picking actor is not the same as a configured transport mode,
        # expose persistent transport-only carriers so material legs can seize
        # and visibly animate the configured fleet.
        for mode in ("forklift","amr"):
            res=self.equipment.get(mode)
            if res is None:
                continue
            # The discrete Resource capacity and the visible/physical carrier registry
            # must describe the same fleet. Older builds skipped carrier creation as soon
            # as *any* worker of that type existed, which could leave (for example) four
            # forklift capacity slots backed by only two forklift objects.
            existing=[w for w in self.workers if w.worker_type==mode]
            required=max(0,int(res.capacity)-len(existing))
            used={w.id for w in self.workers}
            next_index=1
            for _ in range(required):
                while f"{mode.upper()}-{next_index:03d}" in used:
                    next_index += 1
                wid=f"{mode.upper()}-{next_index:03d}"
                next_index += 1
                w=WorkerState(id=wid,worker_type=mode,location=start_loc)
                self.workers.append(w)
                self.transport_only_ids.add(wid)
                self.worker_status[wid]="IDLE"
                used.add(wid)
        self.env.process(self._release_controller(orders))
        self.prepared = True

    def advance_to(self, target_min, max_events=10000):
        if not self.prepared:
            raise RuntimeError("Runtime must be prepared before advancing")
        return self.env.run(until=float(target_min), max_events=max_events)

    def step_event(self):
        if not self.prepared:
            raise RuntimeError("Runtime must be prepared before stepping")
        return self.env.step()

    def _node_xy(self, location):
        if not self.network or not location:
            return None
        try:
            nid=self.network.resolve_location(location, strict=True)
            n=self.network.nodes[nid]
            return {"node_id":nid,"x":float(n.x),"y":float(n.y),"zone":n.zone,"kind":n.kind}
        except Exception:
            return None

    def _motion_position(self, motion, visual_time):
        raw_points=motion.get("path_points") or []
        pts=[]
        if raw_points:
            for i,p in enumerate(raw_points):
                try: pts.append((float(p["x"]),float(p["y"]),f"VISUAL::{i}"))
                except Exception: pass
        else:
            nodes=motion.get("path_nodes") or []
            if not self.network or len(nodes)<2:
                return self._node_xy(motion.get("from_location")) or self._node_xy(motion.get("to_location"))
            for nid in nodes:
                n=self.network.nodes.get(nid)
                if n is not None:
                    pts.append((float(n.x),float(n.y),nid))
        if len(pts)<2:
            return self._node_xy(motion.get("from_location")) or self._node_xy(motion.get("to_location"))
        st=float(motion.get("start_min",0)); en=max(st+1e-9,float(motion.get("estimated_end_min",st)))
        frac=max(0.0,min(1.0,(float(visual_time)-st)/(en-st)))
        seg=[]; total=0.0
        for a,b in zip(pts,pts[1:]):
            d=((b[0]-a[0])**2+(b[1]-a[1])**2)**0.5
            seg.append(d); total+=d
        if total<=0:
            x,y,nid=pts[-1]; return {"node_id":nid,"x":x,"y":y}
        want=frac*total; acc=0.0
        for i,d in enumerate(seg):
            if acc+d>=want:
                q=0 if d<=0 else (want-acc)/d
                a,b=pts[i],pts[i+1]
                return {"node_id":b[2],"x":a[0]+(b[0]-a[0])*q,"y":a[1]+(b[1]-a[1])*q}
            acc+=d
        x,y,nid=pts[-1]; return {"node_id":nid,"x":x,"y":y}


    def _edge_position(self, edge, visual_time):
        if not edge:
            return None
        a=edge.get("from") or {}; b=edge.get("to") or {}
        try:
            st=float(edge.get("start_min",0)); en=max(st+1e-9,float(edge.get("end_min",st)))
            q=max(0.0,min(1.0,(float(visual_time)-st)/(en-st)))
            return {"node_id":edge.get("to_node"),"edge_id":edge.get("edge_id"),
                    "x":float(a["x"])+(float(b["x"])-float(a["x"]))*q,
                    "y":float(a["y"])+(float(b["y"])-float(a["y"]))*q,
                    "edge_progress":q}
        except Exception:
            return None

    def live_snapshot(self, visual_time=None):
        vt=float(self.env.now if visual_time is None else visual_time)
        workers=[]
        for w in self.workers:
            motion=self.active_motion.get(w.id)
            edge=self.active_edge.get(w.id)
            pos=self._edge_position(edge,vt) if edge else (self._motion_position(motion,vt) if motion else self._node_xy(w.location))
            route=[]
            if motion:
                if motion.get("path_points"):
                    route=[{"x":float(p["x"]),"y":float(p["y"])} for p in motion.get("path_points") or []]
                elif self.network:
                    for nid in motion.get("path_nodes") or []:
                        n=self.network.nodes.get(nid)
                        if n is not None: route.append({"x":float(n.x),"y":float(n.y),"node_id":nid})
            tour=self.worker_tour.get(w.id) or {}
            workers.append({
                "worker_id":w.id,"status":self.worker_status.get(w.id,"IDLE"),
                "task_id":self.worker_task.get(w.id),"location":w.location,
                "current_job_id":w.current_job_id,"execution_state":w.execution_state,
                "tasks_completed":w.tasks_completed,"distance_ft":round(w.distance_ft,1),
                "position":pos,"route":route,"current_edge":dict(edge) if edge else None,"tour_route":list(tour.get("points") or []),
                "tour_stops":list(tour.get("stops") or []),
                "task_details":({"order_ids":list(self.tasks[self.worker_task[w.id]].order_ids),"stops":list(self.tasks[self.worker_task[w.id]].stops),"priority":self.tasks[self.worker_task[w.id]].priority} if self.worker_task.get(w.id) in self.tasks else None),
                "destination":motion.get("to_location") if motion else None,
                "bin_route_check":dict(self.worker_bin_route_check.get(w.id) or {}),
            })
        xs=[]; ys=[]
        if self.network:
            for n in self.network.nodes.values():
                try: xs.append(float(n.x)); ys.append(float(n.y))
                except Exception: pass
        bounds={"min_x":min(xs),"max_x":max(xs),"min_y":min(ys),"max_y":max(ys)} if xs and ys else None
        layout = self.route_geometry.layout() if self.route_geometry else None
        return {
            "time_min":round(vt,4),"des_time_min":round(self.env.now,4),
            "next_event_min":round(self.env.peek(),4) if self.env.peek() is not None else None,
            "complete":not bool(self.env.q),
            "orders":len(self.orders),"orders_completed":len(self.order_completed_at),
            "tasks_created":len(self.tasks),
            "tasks_completed":sum(1 for t in self.tasks.values() if t.completed_at is not None),
            "task_queue":len(self.pool.tasks),"workers":workers,"bounds":bounds,
            "orchestrator":self.orchestrator.snapshot(),
            "warehouse_layout":layout,
            "floor_geometry_status":"LOADED" if layout and layout.get("loaded") else "FALLBACK",
            "floor_geometry_counts":(layout or {}).get("counts",{}),
            "floor_geometry_bounds":(layout or {}).get("bounds"),
            "travel_operating_cost":round(self.travel_cost,2),
            "pick_labor_cost":round(self.pick_cost,2),
            "total_operating_cost":round(self.travel_cost+self.pick_cost,2),
            "traffic_conflicts":self.traffic.conflicts if self.traffic else 0,
            "traffic_blocked_minutes":round(sum(self.traffic.blocked.values()),3) if self.traffic else 0,
            "traffic_policy_wait_minutes":round(sum(self.traffic.policy_wait_minutes.values()),3) if self.traffic else 0,
            "traffic_policy_events":dict(self.traffic.policy_events) if self.traffic else {},
            "traffic_policy":dict(self.traffic.policies) if self.traffic else {},
            "event_count":len(self.log),
        }

    def summary(self):
        completed_orders = len(self.order_completed_at)
        order_cycles=[]
        for oid,end in self.order_completed_at.items():
            o=self.orders[oid]; effective_release=release_time(o,self.cfg.get("release",{})); order_cycles.append(end-effective_release)
        total_distance=sum(w.distance_ft for w in self.workers)
        total_worker_minutes=sum(w.travel_minutes+w.pick_minutes for w in self.workers)
        total_idle=sum(w.idle_minutes for w in self.workers)
        makespan=self.env.now
        picker_count=len(self.workers)
        return {
            "scenario":self.cfg.get("name","Concurrent Warehouse"),"orders":len(self.orders),
            "orders_completed":completed_orders,"tasks_created":len(self.tasks),
            "tasks_completed":sum(1 for t in self.tasks.values() if t.completed_at is not None),
            "pickers":picker_count,"actor_type":self.cfg.get("picking",{}).get("actor_type","picker"),"release_mode":self.cfg.get("release",{}).get("mode","continuous"),
            "task_generation_mode":self.cfg.get("task_generation",{}).get("mode","discrete_order"),
            "dispatch_mode":self.cfg.get("dispatch",{}).get("mode","fifo"),
            "simulation_end_minute":round(makespan,3),
            "avg_order_cycle_min":round(sum(order_cycles)/len(order_cycles),3) if order_cycles else 0,
            "avg_task_wait_min":round(sum(self.task_waits)/len(self.task_waits),3) if self.task_waits else 0,
            "total_distance_ft":round(total_distance,3),"travel_operating_cost":round(self.travel_cost,2),
            "pick_labor_cost":round(self.pick_cost,2),"total_operating_cost":round(self.travel_cost+self.pick_cost,2),
            "total_worker_active_min":round(total_worker_minutes,3),"total_worker_idle_min":round(total_idle,3),
            "peak_aisle_occupancy":dict(sorted(self.congestion.peak.items())),
            "physical_network_enabled":self.network is not None,"physical_mode":self.physical_mode,
            "physical_nodes":len(self.network.nodes) if self.network else 0,"physical_edges":len(self.network.edges) if self.network else 0,
            "path_cache_hits":self.network.path_cache_hits if self.network else 0,
            "path_cache_misses":self.network.path_cache_misses if self.network else 0,
            "path_cache_entries":len(self.network._path_cache) if self.network else 0,
            "logging_level":self.log_level,
            "orchestrator":self.orchestrator.snapshot(),
            "traffic_conflicts":self.traffic.conflicts if self.traffic else 0,
            "traffic_blocked_minutes":round(sum(self.traffic.blocked.values()),3) if self.traffic else 0,
            "traffic_policy_wait_minutes":round(sum(self.traffic.policy_wait_minutes.values()),3) if self.traffic else 0,
            "traffic_policy_events":dict(self.traffic.policy_events) if self.traffic else {},
            "traffic_policy":dict(self.traffic.policies) if self.traffic else {},
            "peak_edge_occupancy":dict(self.traffic.edge_peak) if self.traffic else {},
            "peak_intersection_occupancy":dict(self.traffic.node_peak) if self.traffic else {},
            "worker_summary":[{"worker_id":w.id,"tasks_completed":w.tasks_completed,"distance_ft":round(w.distance_ft,1),
                "travel_min":round(w.travel_minutes,2),"pick_min":round(w.pick_minutes,2),"idle_min":round(w.idle_minutes,2),
                "end_location":w.location} for w in self.workers],"event_count":len(self.log),
        }

    def run(self, orders):
        self.prepare(orders)
        self.env.run()
        return self.summary()

def generate_orders(cfg):
    d = cfg.get("demand", {})
    real_orders = d.get("real_orders") or []
    if real_orders:
        orders=[]
        for i,row in enumerate(real_orders):
            orders.append(WarehouseOrder(
                id=str(row.get("id") or f"WMS-{i+1:05d}"),
                release_time=float(row.get("release_time") or 0),
                stops=list(row.get("stops") or []),
                priority=int(row.get("priority") or 100),
                due_time=row.get("due_time"),
                wave_id=row.get("wave_id"),
                attributes=dict(row.get("attributes") or {}),
            ))
        return orders
    n = int(d.get("orders", d.get("entities", 100)))
    release_window = float(d.get("release_window_minutes", 480))
    stops = list(d.get("stops", ["W060508", "W073706", "P031202"]))
    stops_per_order = int(d.get("stops_per_order", min(3, len(stops))))
    rng = random.Random(cfg.get("seed", 42))
    orders = []
    for i in range(n):
        k = max(1, min(stops_per_order, len(stops)))
        selected = rng.sample(stops, k) if len(stops) >= k else list(stops)
        orders.append(WarehouseOrder(
            id=f"ORD-{i+1:05d}",
            release_time=rng.uniform(0, release_window),
            stops=selected,
            priority=1 + (i % 3),
        ))
    return orders
