from __future__ import annotations
from copy import deepcopy
from warehouse_des.control_points import control_configuration_id, control_points_for_layout, map_control_points
from warehouse_des.parking import compile_parking
from warehouse_des.physical.occupancy import compile_occupancy, compile_profiles

MODE_MAP={"walk":"picker","picker":"picker","forklift":"forklift","amr":"amr","agv":"agv","cart":"picker","conveyor":"conveyor"}

def designer_graph_to_physical(graph:dict, warehouse:str|None=None)->dict:
    if not graph or not graph.get('nodes') or not graph.get('edges'):
        raise ValueError('Designer travel graph is empty')
    nodes=[]
    for n in graph['nodes']:
        # Preserve designer semantics so the DES can distinguish rack access
        # points, operational ports and ordinary intersections.
        metadata={k:v for k,v in n.items() if k not in {"id","type","x_ft","y_ft","x","y"}}
        metadata["warehouse"]=warehouse or ""
        nodes.append({"id":str(n['id']),"kind":str(n.get('type','intersection')).lower(),"x":float(n.get('x_ft',n.get('x',0))),"y":float(n.get('y_ft',n.get('y',0))),"metadata":metadata})
    # Controlled aisles are physical occupancy resources.  Prefer explicit edge_ids
    # authored by the designer, but geometrically recover membership when a
    # control rectangle has no edge_ids (older/saved layouts can contain these).
    controls=graph.get("traffic_controls") or []
    node_xy={str(n['id']):(float(n.get('x_ft',n.get('x',0))),float(n.get('y_ft',n.get('y',0)))) for n in graph['nodes']}
    # Legacy Designer projects often have many rack-serving aisle paths but only a
    # handful of explicit traffic-control rectangles.  Any path that owns rack
    # access spurs is, by definition, a picking aisle and must become one physical
    # occupancy domain.  Explicit traffic controls remain authoritative overrides.
    rack_serving_path_ids={
        str(e.get('path_id')) for e in graph.get('edges',[])
        if e.get('path_id') and (e.get('access') or e.get('rack_id'))
    }
    # A single visible rack aisle can be split into multiple Designer path IDs
    # after manual edits, joins, or repair operations.  Build canonical legacy
    # corridor groups from graph geometry so collinear connected rack-serving
    # fragments share one capacity-1 occupancy resource.
    parent={pid:pid for pid in rack_serving_path_ids}
    def find(x):
        while parent.get(x,x)!=x:
            parent[x]=parent[parent[x]]; x=parent[x]
        return x
    def union(a,b):
        if a not in parent or b not in parent:return
        ra,rb=find(a),find(b)
        if ra!=rb:
            lo,hi=sorted((ra,rb)); parent[hi]=lo
    path_vectors={pid:[] for pid in rack_serving_path_ids}
    path_nodes={pid:set() for pid in rack_serving_path_ids}
    for e in graph.get('edges',[]):
        pid=str(e.get('path_id') or '')
        if pid not in rack_serving_path_ids or e.get('access'):continue
        a=node_xy.get(str(e.get('from'))); b=node_xy.get(str(e.get('to')))
        if not a or not b:continue
        dx,dy=b[0]-a[0],b[1]-a[1]; mag=(dx*dx+dy*dy)**0.5
        if mag>1e-9:path_vectors[pid].append((dx/mag,dy/mag,mag))
        path_nodes[pid].update((str(e.get('from')),str(e.get('to'))))
    def dominant(pid):
        vecs=path_vectors.get(pid) or []
        if not vecs:return None
        # Direction is signless for collinearity; use the longest segment.
        x,y,_=max(vecs,key=lambda v:v[2]); return (x,y)
    pids=sorted(rack_serving_path_ids)
    for i,a in enumerate(pids):
        va=dominant(a)
        if not va:continue
        for b in pids[i+1:]:
            if not (path_nodes[a] & path_nodes[b]):continue
            vb=dominant(b)
            if not vb:continue
            if abs(va[0]*vb[0]+va[1]*vb[1])>=0.97:union(a,b)
    # Topology-normalization connectors explicitly name their source/target paths.
    # Merge those only when the two rack-serving fragments are also collinear.
    for e in graph.get('edges',[]):
        a=str(e.get('source_path_id') or ''); b=str(e.get('target_path_id') or '')
        if a in rack_serving_path_ids and b in rack_serving_path_ids:
            va,vb=dominant(a),dominant(b)
            if va and vb and abs(va[0]*vb[0]+va[1]*vb[1])>=0.97:union(a,b)
    corridor_id={pid:f"CORRIDOR::{find(pid)}" for pid in rack_serving_path_ids}
    explicit_control_by_edge={}
    for c in controls:
        if not c.get("enabled",True): continue
        for eid in c.get("edge_ids") or []:
            explicit_control_by_edge[str(eid)]=c
    def recovered_control(e):
        eid=str(e.get('id',''))
        if eid in explicit_control_by_edge:return explicit_control_by_edge[eid]
        a=node_xy.get(str(e.get('from')));b=node_xy.get(str(e.get('to')))
        if not a or not b:return None
        mx=(a[0]+b[0])/2;my=(a[1]+b[1])/2
        for c in controls:
            if not c.get('enabled',True) or (c.get('edge_ids') or []): continue
            x=float(c.get('x_ft',c.get('x',0)));y=float(c.get('y_ft',c.get('y',0)))
            w=float(c.get('width_ft',c.get('w',0)));h=float(c.get('height_ft',c.get('h',0)))
            if x <= mx <= x+w and y <= my <= y+h:return c
        return None
    edges=[]
    for i,e in enumerate(graph['edges'],1):
        modes=[]
        for m in e.get('modes') or ['walk']:
            mm=MODE_MAP.get(str(m).lower(),str(m).lower())
            if mm not in modes:modes.append(mm)
        physical_aisle_id=str(e.get('physical_aisle_id') or '').strip() or None
        path_id=str(e.get('path_id') or '').strip() or None
        c=next((x for x in controls if x.get('enabled',True) and physical_aisle_id and str(x.get('physical_aisle_id') or '').strip()==physical_aisle_id),None) or recovered_control(e)
        # If semantic aisle identity is absent, derive a stable aisle identity from
        # the rack-serving Designer path.  This makes legacy rack aisles capacity-1
        # without accidentally locking main/cross-aisle paths that serve no racks.
        if not physical_aisle_id and path_id and path_id in rack_serving_path_ids:
            physical_aisle_id=corridor_id.get(path_id) or f"PATH::{path_id}"
        # A physical aisle is one occupancy resource regardless of how individual
        # Designer edges were authored. Older projects can mix control IDs, legacy
        # control_group values, and access-spur edges; canonicalize all of those to
        # the semantic physical aisle ID so the runtime never releases/reacquires
        # a capacity-1 aisle lock in the middle of the same aisle.
        if not physical_aisle_id and c:
            physical_aisle_id=str(c.get('physical_aisle_id') or '').strip() or None
        group=(f"AISLE::{physical_aisle_id}" if physical_aisle_id else (e.get("control_group") or (c.get('id') if c else None)))
        # Rack-serving physical aisles model a real one-forklift corridor.
        # Once an edge belongs to a physical aisle, its occupancy capacity is
        # always one.  Main/cross aisles without a physical aisle identity keep
        # their configured capacity.
        cap=1 if physical_aisle_id else max(1,int((c or {}).get('capacity',e.get('control_capacity',1))))
        clearance=float((c or {}).get('clearance_seconds',e.get('control_clearance_s',0)) or 0)
        edges.append({"id":str(e.get('id') or f'DE{i:05d}'),"a":str(e['from']),"b":str(e['to']),"distance_ft":float(e.get('length_ft',1)),"capacity":max(1,int(e.get('capacity',1))),"bidirectional":False,"speed_limit_ft_s":float(e.get('speed_ft_s',0) or 0) or None,"allowed_modes":modes,"control_group":group,"control_capacity":cap,"control_clearance_s":clearance,"physical_aisle_id":physical_aisle_id})
    policy_points=deepcopy(graph.get("traffic_policy_points") or [])
    return {"nodes":nodes,"edges":edges,"metadata":{"warehouse":warehouse,"source":"warehouse-layout-designer","traffic_policies":deepcopy(graph.get("traffic_policies") or {}),"traffic_policy_points":policy_points}}

def compile_runtime_package(pkg:dict)->dict:
    supported={'warehouse-simulation-runtime-v1','warehouse-simulation-runtime-v2','warehouse-simulation-runtime-v3'}
    if pkg.get('schema') not in supported:
        raise ValueError('Expected a supported warehouse-simulation-runtime package (v1/v2/v3)')
    graph=(pkg.get('layout') or {}).get('travel_graph')
    physical=designer_graph_to_physical(graph,pkg.get('warehouse_name'))
    if len(physical['nodes']) < 2:
        raise ValueError('Travel graph requires at least two nodes')

    demand=deepcopy(pkg.get('demand') or {}); supply=deepcopy(pkg.get('supply') or {})
    shift=float(demand.get('shift_hours',8))*60
    rate=float(demand.get('orders_per_hour',0))
    orders=max(1,round(rate*shift/60)) if rate>0 else 1
    avg_lines=max(1,round(float(demand.get('avg_lines_per_order',1))))

    # Executable task locations come from rack access points, not arbitrary
    # graph intersections. This turns layout semantics into warehouse work.
    rack_nodes=[n['id'] for n in physical['nodes'] if n.get('kind')=='rack_access']
    if not rack_nodes:
        raise ValueError('No rack access points found. Generate rack access points before applying the layout.')

    # For forklift picking, stage at the forklift IN port of the Pack/Drop zone.
    # Fall back to the operational zone, then the first forklift-reachable node.
    raw_nodes={str(n.get('id')):n for n in (graph or {}).get('nodes',[])}
    pack_candidates=[]
    for n in physical['nodes']:
        raw=raw_nodes.get(n['id'],{})
        if n.get('kind')=='operational_port' and str(raw.get('mode','')).lower()=='forklift' and str(raw.get('role','')).lower()=='in':
            pack_candidates.append(n['id'])
    if not pack_candidates:
        pack_candidates=[n['id'] for n in physical['nodes'] if n.get('kind')=='operational_zone']
    start_location=pack_candidates[0] if pack_candidates else physical['nodes'][0]['id']
    authored_start = start_location
    # An IN port is one-way into an operational zone. Start/return on the
    # travel-network side of that port so a forklift can depart again.
    if start_location.startswith("OPPORT:"):
        for e in (graph or {}).get('edges',[]):
            if e.get('to')==start_location and 'forklift' in [str(m).lower() for m in (e.get('modes') or [])]:
                start_location=str(e.get('from')); break

    forklift_count=max(0,int(supply.get('forklifts',0)))
    actor_type='forklift' if forklift_count>0 else 'picker'
    actor_count=forklift_count if forklift_count>0 else max(1,int(supply.get('pickers',1)))
    forklift_base_speed=float(supply.get('forklift_speed_ft_s',6) or 6)
    forklift_efficiency=max(0.1,float(supply.get('forklift_efficiency',1) or 1))
    forklift_speed=forklift_base_speed*forklift_efficiency
    forklift_cost=float(supply.get('forklift_cost_per_hour',0) or 0)
    picker_speed=float(supply.get('picker_speed_ft_s',4) or 4)

    # Only generate work for rack locations reachable from the selected staging
    # point in the actor's directed/mode-compatible network. Disconnected rack
    # access points remain visible in the designer but cannot create impossible
    # DES tasks.
    adjacency={}
    for e in physical['edges']:
        if actor_type in (e.get('allowed_modes') or []):
            adjacency.setdefault(e['a'],[]).append(e['b'])
    reachable={start_location}; stack=[start_location]
    while stack:
        u=stack.pop()
        for v in adjacency.get(u,[]):
            if v not in reachable:
                reachable.add(v); stack.append(v)
    reachable_racks=[nid for nid in rack_nodes if nid in reachable]
    staging_fallback=False
    if not reachable_racks:
        # The Pack/Drop connector may not yet be joined to the main travel graph.
        # Keep the DES useful by selecting the forklift component containing the
        # most rack access points and stage at its node nearest the Pack/Drop.
        undirected={}
        for e in physical['edges']:
            if actor_type in (e.get('allowed_modes') or []):
                undirected.setdefault(e['a'],set()).add(e['b']); undirected.setdefault(e['b'],set()).add(e['a'])
        unseen=set(undirected); comps=[]
        while unseen:
            root=unseen.pop(); comp={root}; todo=[root]
            while todo:
                u=todo.pop()
                for v in undirected.get(u,set()):
                    if v not in comp:
                        comp.add(v); unseen.discard(v); todo.append(v)
            comps.append(comp)
        rackset=set(rack_nodes)
        best=max(comps,key=lambda c:len(c & rackset),default=set())
        if not best or not (best & rackset):
            raise ValueError(f'No {actor_type}-connected rack access component exists in the travel graph.')
        node_by_id={n['id']:n for n in physical['nodes']}
        target=node_by_id.get(start_location,{"x":0,"y":0})
        candidates=[nid for nid in best if node_by_id.get(nid,{}).get('kind')=='intersection'] or list(best)
        start_location=min(candidates,key=lambda nid:(node_by_id[nid]['x']-target.get('x',0))**2+(node_by_id[nid]['y']-target.get('y',0))**2)
        reachable=set(); stack=[start_location]; reachable.add(start_location)
        while stack:
            u=stack.pop()
            for v in adjacency.get(u,[]):
                if v not in reachable:
                    reachable.add(v); stack.append(v)
        reachable_racks=[nid for nid in rack_nodes if nid in reachable]
        staging_fallback=True
    if not reachable_racks:
        raise ValueError(f'No {actor_type}-reachable rack access points are available.')

    # Logical storage bins are Rack × Bay × Level. They retain stable IDs while
    # business/SAP names can be imported independently. A bin resolves to a
    # physical rack-access node for travel; level remains task metadata rather
    # than a separate horizontal graph node.
    raw_racks=(pkg.get("layout") or {}).get("racks") or []
    access_by_rack_bay={}
    for n in physical['nodes']:
        if n.get('kind')!='rack_access' or n['id'] not in reachable_racks:
            continue
        md=n.get('metadata') or {}
        key=(str(md.get('rack_id','')),int(md.get('bay',0) or 0))
        access_by_rack_bay.setdefault(key,[]).append(n['id'])
    bin_catalog=[]; bin_access_stops=[]
    for rack in raw_racks:
        for b in rack.get('bins') or []:
            key=(str(rack.get('id','')),int(b.get('bay',0) or 0))
            access=access_by_rack_bay.get(key) or []
            if not access:
                continue
            preferred=next((x for x in access if x.endswith(':A')),access[0])
            bin_catalog.append({
                'id':str(b.get('id','')), 'bin_name':str(b.get('bin_name') or b.get('generated_name') or b.get('id','')),
                'generated_name':str(b.get('generated_name','')), 'rack_id':str(rack.get('id','')), 'rack_name':str(rack.get('name','')),
                'bay':int(b.get('bay',0) or 0), 'level':int(b.get('level',0) or 0), 'access_node':preferred,
                'authoritative_access_node_id':str(b.get('access_node_id') or ''), 'physical_aisle_id':str(b.get('physical_aisle_id') or rack.get('physical_aisle_id') or ''),
                'warehouse_number':str(b.get('warehouse_number','')), 'storage_type':str(b.get('storage_type','')), 'source_system':str(b.get('source_system','SIM'))
            })
            bin_access_stops.append(preferred)
    mapped_bins=sum(1 for b in bin_catalog if b['bin_name'] and b['bin_name']!=b['generated_name'])
    demand_stops=bin_access_stops or reachable_racks
    # Resolve WMS/business bin identity to the executable graph access node in this
    # applied Designer model. Reconciliation exports may carry a Spatial-Master
    # access id that differs from the graph's rack-face access id; the applied
    # warehouse is authoritative for execution routing.
    access_by_wms_bin={}
    for b in bin_catalog:
        for key in (b.get('bin_name'), b.get('generated_name')):
            k=str(key or '').strip().upper()
            if k and b.get('access_node') in reachable:
                access_by_wms_bin.setdefault(k,b.get('access_node'))

    # Data/SAP may replace generated demand with an actual reconciled WMS workload.
    # WMS identity remains in task attributes; travel uses the resolved Spatial access node.
    data_input=deepcopy(pkg.get('data_input') or {'mode':'generated','ready':True})
    real_orders=[]
    if data_input.get('mode')=='real_wms' and data_input.get('ready'):
        grouped={}
        for row in data_input.get('workload') or []:
            access=str(row.get('source_access_node_id') or '')
            if not access or access not in reachable:
                access=access_by_wms_bin.get(str(row.get('source_bin') or row.get('source_spatial_bin') or '').strip().upper(),'')
            if not access or access not in reachable:
                continue
            oid=str(row.get('to_number') or row.get('delivery') or f"WMS-{len(grouped)+1:05d}")
            g=grouped.setdefault(oid,{'id':oid,'release_time':float(row.get('release_min') or 0),'stops':[],'attributes':{'source':'SAP_WM','delivery':row.get('delivery'),'wm_rows':[]}})
            g['release_time']=min(g['release_time'],float(row.get('release_min') or 0))
            g['stops'].append(access)
            g['attributes']['wm_rows'].append({**{k:row.get(k) for k in ('task_id','item','material','source_bin','source_storage_type','destination_bin','destination_storage_type','source_spatial_bin','source_status','source_access_node_id','source_physical_aisle_id')}, 'source_executable_access_node_id':access})
        real_orders=list(grouped.values())
        if not real_orders:
            raise ValueError('Real WMS data is selected, but none of the reconciled tasks are reachable on the applied travel network.')

    # Compile the Designer warehouse-process selection into an executable
    # material-flow pipeline.  Picking remains a resource task; after the
    # picker/forklift drops the picked load, the material entity continues
    # through the selected operational stages independently of that resource.
    process_config=deepcopy(pkg.get("process_config") or {})
    outbound_cfg=(process_config.get("outbound") or {})
    outbound_steps=(outbound_cfg.get("steps") or {}) if outbound_cfg.get("enabled") else {}
    op_zones=list((graph or {}).get("operational_zones") or [])
    role_aliases={
        "drop_induction":["drop","induction"],
        "packing":["consolidation","pack","packing"],
        "shipping_staging":["staging","shipping_staging"],
        "loading":["loading"],
        "ship":["shipping"],
    }
    stage_order=["drop_induction","packing","shipping_staging","loading","ship"]
    material_stages=[]; used=set()
    for step in stage_order:
        if not outbound_steps.get(step):
            continue
        aliases=role_aliases[step]
        z=next((x for x in op_zones if str(x.get("role","")).lower() in aliases and x.get("id") not in used),None)
        # Ship is often represented by a terminating Loading zone rather than
        # a separate Shipping object.  Do not duplicate that physical stage.
        if step=="ship" and z is None:
            z=next((x for x in reversed(material_stages) if x.get("terminate")),None)
            if z is not None:
                continue
        if z is None:
            continue
        used.add(z.get("id"))
        role=str(z.get("role") or step).lower()
        material_stages.append({
            "step":step,"node_id":str(z.get("id")),"name":str(z.get("name") or role.replace("_"," ").title()),
            "role":role,"processing_time_s":float(z.get("processing_time_s",0) or 0),
            "input_mode":str(z.get("input_mode") or "forklift").lower(),
            "output_mode":str(z.get("output_mode") or "forklift").lower(),
            "terminate":bool(z.get("material_flow_terminated") or z.get("terminate")),
        })

    layout=pkg["layout"]
    destination_types = {"pack": "PACKING_STATION", "packing": "PACKING_STATION",
                         "consolidation": "PACKING_STATION", "staging": "SHIPPING_STAGING",
                         "shipping_staging": "SHIPPING_STAGING", "loading": "LOADING_DOCK",
                         "shipping": "LOADING_DOCK", "loading_dock": "LOADING_DOCK",
                         "drop": "DROP_ZONE", "induction": "DROP_ZONE", "drop_induction": "DROP_ZONE"}
    destinations = {str(z["id"]): {"id": z["id"], "type": destination_types.get(z.get("role"), "OTHER"),
                                   "name": z.get("name")} for z in op_zones if z.get("id")}
    for node in raw_nodes.values():
        zone = destinations.get("OP:" + str(node.get("operational_zone_id")))
        if zone and node.get("type") == "operational_port":
            destinations[node["id"]] = zone
    if authored_start in destinations and (authored_start == start_location or any(
            e.get("from") == start_location and e.get("to") == authored_start for e in graph["edges"])):
        destinations[start_location] = destinations[authored_start]
    policies=deepcopy((layout.get("traffic_policies") if "traffic_policies" in layout else graph.get("traffic_policies")) or {})
    compiled_points=physical["metadata"]["traffic_policy_points"]
    authored_points=control_points_for_layout(layout,compiled_points)
    diagnostics=map_control_points(authored_points,physical["nodes"],physical["edges"],reachable,pkg.get("warehouse_id"),policies)
    scenario={
      "parking":compile_parking(layout, graph, supply),
      "operational_destinations":destinations,
      "name":f"{pkg.get('warehouse_name','Warehouse')} - Rack Task DES",
      "warehouse":pkg.get('warehouse_name','Warehouse'),"seed":int(demand.get("seed",42)),"physical_mode":"strict","physical_network":physical,
      "resources":{"picker":{"capacity":max(1,int(supply.get('pickers',1)))},"packer":{"capacity":max(0,int(supply.get('packers',0)))},"forklift":{"capacity":forklift_count},"amr":{"capacity":max(0,int(supply.get('amrs',0))) }},
      "travel":{"picker_speed_ft_per_sec":picker_speed,"forklift_speed_ft_per_sec":forklift_speed,"forklift_base_speed_ft_per_sec":forklift_base_speed,"forklift_efficiency":forklift_efficiency,"forklift_cost_per_hour":forklift_cost,
        "motion":{
          "enabled":bool(supply.get("motion_physics_enabled",True)),
          "accel_ft_s2":float(supply.get("forklift_accel_ft_s2",2.0) or 2.0),
          "decel_ft_s2":float(supply.get("forklift_decel_ft_s2",2.5) or 2.5),
          "turn_speed_ft_s":float(supply.get("forklift_turn_speed_ft_s",2.5) or 2.5),
          "loaded_speed_factor":float(supply.get("forklift_loaded_speed_factor",0.8) or 0.8),
          "sharp_turn_deg":float(supply.get("sharp_turn_deg",35.0) or 35.0)
        }},
      "picking":{"actor_type":actor_type,"worker_count":actor_count,"start_location":start_location,"return_to":start_location,
        # Warehouse-observed service-time model.  These components are kept
        # separately so every run can explain exactly how rack service time was
        # calculated instead of hiding it inside a level lookup table.
        "service_time_model":str(supply.get("service_time_model") or "observed_components"),
        "pick_seconds_per_stop":float(supply.get("pick_time_seconds",supply.get("pick_seconds_per_stop",6.89)) or 0),
        "confirm_seconds":float(supply.get("confirm_time_seconds",1.10) or 0),
        "align_seconds":float(supply.get("align_time_seconds",6.24) or 0),
        "seconds_per_level":float(supply.get("seconds_per_level",4.71) or 0),
        "pick_seconds_by_level":deepcopy(supply.get("pick_seconds_by_level") or {}),
        "vertical_motion":{
          "enabled":bool(supply.get("forklift_vertical_motion_enabled",True)),
          "level_height_ft":float(supply.get("bin_level_height_ft",3.0) or 3.0),
          "base_pick_height_ft":float(supply.get("base_pick_height_ft",0.0) or 0.0),
          "lift_speed_ft_s":float(supply.get("forklift_lift_speed_ft_s",1.0) or 1.0),
          "lower_speed_ft_s":float(supply.get("forklift_lower_speed_ft_s",1.2) or 1.2),
          "fork_cycle_seconds":float(supply.get("fork_cycle_seconds",6.0) or 6.0)
        },
        "drop_seconds_per_task":float(supply.get("drop_time_seconds",supply.get("drop_seconds_per_task",86.49)) or 0)},
      "demand":{"orders":len(real_orders) if real_orders else orders,"release_window_minutes":max([shift]+[float(x.get('release_time',0)) for x in real_orders]),"stops":demand_stops,"stops_per_order":min(avg_lines,len(demand_stops)),"source":"real_wms" if real_orders else "generated","real_orders":real_orders},
      "release":{"mode":"historical" if real_orders else str(demand.get('release_mode','continuous')).lower(),"wave_interval_minutes":float(demand.get("wave_interval_minutes",120))},
      "dispatch":{"mode":"graph_nearest"},
      "traffic":{"routing_occupancy_penalty_ft":60,"within_capacity_slowdown":0.12,"policies":policies,
                 "control_points":[point for point in diagnostics if point["mapped"]],
                 "control_point_diagnostics":diagnostics,
                 "control_point_identity":{"warehouse_id":pkg.get("warehouse_id"),"project_id":pkg.get("project_id"),
                                           "project_revision":pkg.get("project_revision"),
                                           "configuration_id":control_configuration_id(pkg["layout"])},
                 "control_point_counts":{"authored":len(authored_points),
                                         "enabled":sum(point.get("enabled") is not False for point in authored_points),
                                         "compiled":len(compiled_points),"mapped":sum(point["mapped"] for point in diagnostics)}},
      "task_generation":{"mode":"discrete_order","batch_size":1,"source":"logical_bins","bin_catalog":bin_catalog},
      "process_config":process_config,
      "material_flow":{"enabled":bool(material_stages),"process":"outbound","stages":material_stages},
      "data_input":{k:v for k,v in data_input.items() if k!='workload'},
      "designer_runtime":{"rack_access_locations":len(rack_nodes),"reachable_rack_access_locations":len(reachable_racks),"unreachable_rack_access_locations":len(rack_nodes)-len(reachable_racks),"logical_bins":sum(len(r.get("bins") or []) for r in raw_racks),"reachable_logical_bins":len(bin_catalog),"mapped_logical_bins":mapped_bins,"start_location":start_location,"actor_type":actor_type,"worker_count":actor_count,"staging_fallback":staging_fallback,"material_stages":len(material_stages),"data_source":"real_wms" if real_orders else "generated","real_wms_orders":len(real_orders)},
    }
    profiles = compile_profiles(supply)
    compile_occupancy(pkg["layout"], graph, physical["edges"], profiles)
    approach_names = {p["id"]: p.get("name") or p["id"] for p in pkg["layout"].get("paths", [])
                      if p.get("network_role") == "aisle_approach"}
    raw_by_id = {e.get("id"): e for e in graph["edges"]}
    for edge in physical["edges"]:
        raw = raw_by_id.get(edge["id"], {})
        edge["width_ft"] = raw.get("width_ft")
        edge["aisle_approach"] = approach_names.get(raw.get("path_id"))
    scenario["traffic"]["physical_profiles"] = profiles
    scenario["traffic"]["profile_by_mode"] = supply.get("profile_by_mode") or {}
    add_parking_topology(physical, scenario["parking"])
    return scenario


def add_parking_topology(physical, parking):
    for bay in parking["compiled"]:
        physical["nodes"].append({"id": bay["node_id"], "kind": "parking_position",
                                  "x": float(bay["x_ft"]), "y": float(bay["y_ft"])})
        physical["edges"].append(bay["connection"])

