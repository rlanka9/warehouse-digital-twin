from __future__ import annotations
from copy import deepcopy
from pathlib import Path
from typing import Any
import json
import os
import sys
import shutil
import hashlib
import uuid
import csv
import io
import re
import difflib
import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi.responses import FileResponse
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from warehouse_des.process.model import ProcessModel
from studio.build_info import BUILD_VERSION, BUILD_NUMBER, PRODUCT_NAME, build_info
from studio.project_store import project_router
from warehouse_des.simulation import Simulation, generate
from warehouse_des.runtime import ConcurrentWarehouseRuntime, generate_orders
from warehouse_des.designer import add_parking_topology, compile_runtime_package, designer_graph_to_physical
from warehouse_des.physical.occupancy import compile_occupancy, compile_profiles, following_configuration_id
from warehouse_des.control_points import control_configuration_id
from warehouse_des.parking import compile_parking
from warehouse_des.spatial_master import infer_spatial_master, designer_mapping_rows, build_layout_hierarchy, apply_storage_profile, apply_aisle_profile, RACK_PROFILE_PRESETS
from warehouse_des.layout_mapping import apply_layout_mapping, validate_layout_anchors, spatial_mapping_rows, build_zone_block_plan, generate_zone_block_anchors, build_designer_handoff, build_designer_project, build_aisle_modules, module_anchor
from warehouse_des.layout_evidence import analyze_layout_labels, reconcile_layout_aisles, build_drawing_guided_aisle_plan
from warehouse_des.spatial_rules import propose_spatial_rule_profile, apply_spatial_rule_profile, classify_spatial_exception, build_rule_prompt_context
from warehouse_des.physical import (
    load_network, graph_pick_catalog, balanced_graph_sample, infer_history_root,
    historical_outbound_pick_catalog, business_location_id, DerivedWarehouseGeometry, CalibratedWarehouseGeometry, load_spatial_model,
)

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "studio" / "static" / "index.html"

app = FastAPI(title="Warehouse Simulation Studio", version=BUILD_NUMBER)

APPLIED_DESIGNER_RUNTIME: dict[str, Any] | None = None
DESIGNER_PROJECT_HANDOFFS: dict[str, dict[str, Any]] = {}
CURRENT_DESIGNER_SPATIAL_CONTEXT: dict[str, Any] | None = None
SPATIAL_CONTEXT_STATE_FILE = ROOT / ".studio_state" / "current_spatial_context.json"
DATA_SAP_STATE: dict[str, Any] = {"selected_mode":"generated", "ready_wms_data":None}
LATEST_WMS_NETWORK_DIAGNOSTIC: dict[str, Any] | None = None
LATEST_WMS_WORKLOAD_SOURCE: dict[str, Any] | None = None

class RunRequest(BaseModel):
    process: dict[str, Any]
    scenario: dict[str, Any]

class ExperimentRequest(BaseModel):
    process: dict[str, Any]
    scenario: dict[str, Any]
    picker_values: list[int]
    dock_values: list[int]

class ValidateRequest(BaseModel):
    process: dict[str, Any]

class RuntimeRequest(BaseModel):
    scenario: dict[str, Any]


class LiveAdvanceRequest(BaseModel):
    session_id: str
    delta_minutes: float = 0.1
    target_min: float | None = None
    after_event_cursor: int | None = None
    max_events: int = 20000
    # Optional study horizon supplied by the simulation UI. Reaching the
    # selected horizon is a valid completed experiment even when backlog and
    # future DES events remain in the queue.
    horizon_min: float | None = None

class LiveSessionRequest(BaseModel):
    session_id: str

LIVE_SESSIONS: dict[str, dict[str, Any]] = {}
ACTIVE_LIVE_SESSION_ID: str | None = None
LATEST_RUN_ANALYTICS: dict[str, Any] | None = None

# Persistent user data is intentionally stored outside the versioned application
# directory so upgrading/unzipping a new build does not fragment run history.
# Set WDT_DATA_DIR to override the default location. Automated pytest runs are
# isolated from the user library even when they exercise persistence endpoints.
def _default_data_root() -> Path:
    override=os.environ.get("WDT_DATA_DIR") or os.environ.get("WAREHOUSE_TWIN_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST"):
        return ROOT / ".studio_test_state"
    return Path.home() / "WarehouseDigitalTwinData"

PERSISTENT_DATA_ROOT = _default_data_root()
app.include_router(project_router(lambda: PERSISTENT_DATA_ROOT))
ANALYTICS_RUN_DIR = PERSISTENT_DATA_ROOT / "simulation_runs"
OBSERVED_BASELINE_FILE = PERSISTENT_DATA_ROOT / "observed_as_is_baseline.json"
LEGACY_LOCAL_STATE_DIR = ROOT / ".studio_state"

def _file_digest(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return ""

def _legacy_state_candidates() -> list[Path]:
    candidates=[LEGACY_LOCAL_STATE_DIR]
    # When downloaded builds are extracted into sibling version folders, look
    # one level up for older copies of this same product and migrate their state.
    try:
        parent=ROOT.parent.parent
        if parent.exists():
            for p in parent.glob("*/dtwin_v05_network_complete/.studio_state"):
                if p not in candidates:
                    candidates.append(p)
            for p in parent.glob("*/.studio_state"):
                if p not in candidates:
                    candidates.append(p)
    except Exception:
        pass
    return candidates

def _migrate_legacy_user_state() -> dict[str, int]:
    # Never migrate developer/test artifacts into the user-visible library.
    if "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST"):
        return {"runs":0,"baseline":0}
    migrated_runs=0; migrated_baseline=0
    try:
        ANALYTICS_RUN_DIR.mkdir(parents=True,exist_ok=True)
        existing_hashes={_file_digest(p) for p in ANALYTICS_RUN_DIR.glob("run_*.json")}
        for state_dir in _legacy_state_candidates():
            legacy_runs=state_dir / "simulation_runs"
            if legacy_runs.exists():
                for src in legacy_runs.glob("run_*.json"):
                    digest=_file_digest(src)
                    if not digest or digest in existing_hashes:
                        continue
                    dst=ANALYTICS_RUN_DIR / src.name
                    if dst.exists():
                        dst=ANALYTICS_RUN_DIR / f"{src.stem}_{digest[:8]}{src.suffix}"
                    shutil.copy2(src,dst); existing_hashes.add(digest); migrated_runs+=1
        if not OBSERVED_BASELINE_FILE.exists():
            for state_dir in _legacy_state_candidates():
                src=state_dir / "observed_as_is_baseline.json"
                if src.exists():
                    OBSERVED_BASELINE_FILE.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(src,OBSERVED_BASELINE_FILE); migrated_baseline=1; break
    except Exception:
        pass
    return {"runs":migrated_runs,"baseline":migrated_baseline}

STATE_MIGRATION_RESULT = _migrate_legacy_user_state()
try:
    OBSERVED_ASIS_BASELINE: dict[str, Any] = json.loads(OBSERVED_BASELINE_FILE.read_text(encoding="utf-8")) if OBSERVED_BASELINE_FILE.exists() else {}
except Exception:
    OBSERVED_ASIS_BASELINE = {}

def _runtime_scenario(scenario: dict[str, Any]) -> dict[str, Any]:
    scenario=dict(scenario)
    if scenario.get("physical_network")=="reference":
        scenario["physical_network"]=str(Path(__file__).resolve().parents[1]/"config"/"networks"/"reference_warehouse.json")
    elif scenario.get("physical_network")=="pa2_path":
        scenario.pop("physical_network", None)
        if not scenario.get("physical_network_path"):
            raise ValueError("PA2 graph path is required")
    return scenario


class ObservedBaselineRequest(BaseModel):
    metrics: dict[str, Any] = {}
    source: str | None = None
    notes: str | None = None


def _pct(values, q):
    vals=sorted(float(x) for x in values if x is not None)
    if not vals: return 0.0
    if len(vals)==1: return vals[0]
    pos=(len(vals)-1)*float(q)
    lo=int(math.floor(pos)); hi=int(math.ceil(pos))
    if lo==hi: return vals[lo]
    return vals[lo]+(vals[hi]-vals[lo])*(pos-lo)


def _aisle_integrity_from_events(rt, events: list[dict[str, Any]], makespan: float) -> dict[str, Any]:
    """Independently reconstruct controlled-aisle occupancy from the event log.

    This validator intentionally does not trust the TrafficManager's current occupancy
    counters.  It replays CONTROL_AISLE_ENTER / EXIT events and flags any interval
    whose reconstructed occupancy exceeds the configured capacity.
    """
    capacities={}
    try:
        capacities={str(k):int(getattr(v,"capacity",1) or 1) for k,v in (getattr(getattr(rt,"traffic",None),"gr",{}) or {}).items()}
    except Exception:
        capacities={}
    active=defaultdict(set)
    entered_at={}
    entries=defaultdict(int); requests=defaultdict(int); waits=defaultdict(list); occupancy_min=defaultdict(float)
    peak=defaultdict(int); longest=defaultdict(float); violations=[]
    for e in events:
        typ=str(e.get("event") or ""); group=str(e.get("control_group") or "")
        if not group or typ not in {"CONTROL_AISLE_REQUEST","CONTROL_AISLE_WAIT","CONTROL_AISLE_ENTER","CONTROL_AISLE_EXIT"}:
            continue
        t=float(e.get("time_min") or 0); wid=str(e.get("worker_id") or "UNKNOWN")
        if typ=="CONTROL_AISLE_REQUEST":
            requests[group]+=1
        elif typ=="CONTROL_AISLE_WAIT":
            waits[group].append(float(e.get("wait_min") or 0))
        elif typ=="CONTROL_AISLE_ENTER":
            entries[group]+=1
            active[group].add(wid); entered_at[(group,wid)]=t
            occ=len(active[group]); peak[group]=max(peak[group],occ)
            cap=max(1,int(capacities.get(group,1)))
            if occ>cap:
                violations.append({"time_min":round(t,6),"aisle":group,"capacity":cap,"occupancy":occ,"workers":sorted(active[group])})
        elif typ=="CONTROL_AISLE_EXIT":
            start=entered_at.pop((group,wid),None)
            if start is not None:
                dur=max(0.0,t-start); occupancy_min[group]+=dur; longest[group]=max(longest[group],dur)
            active[group].discard(wid)
    # Fixed-horizon runs can stop while a forklift is still inside an aisle. Close
    # those open intervals at the analysis boundary so occupancy duration stays exact.
    for (group,wid),start in list(entered_at.items()):
        dur=max(0.0,float(makespan)-float(start)); occupancy_min[group]+=dur; longest[group]=max(longest[group],dur)
    all_groups=sorted(set(capacities)|set(entries)|set(requests)|set(waits)|set(peak))
    aisle_rows=[]
    for group in all_groups:
        w=waits.get(group,[])
        aisle_rows.append({
            "aisle":group,"capacity":max(1,int(capacities.get(group,1))),"requests":int(requests.get(group,0)),
            "entries":int(entries.get(group,0)),"wait_events":len(w),"total_wait_min":round(sum(w),3),
            "avg_wait_min":round(statistics.mean(w),3) if w else 0,"p95_wait_min":round(_pct(w,.95),3),
            "max_wait_min":round(max(w),3) if w else 0,"peak_occupancy":int(peak.get(group,0)),
            "occupancy_min":round(float(occupancy_min.get(group,0)),3),"longest_occupancy_min":round(float(longest.get(group,0)),3),
            "violations":sum(1 for x in violations if x["aisle"]==group),
        })
    exercised=sum(x["entries"] for x in aisle_rows)
    max_occ=max([x["peak_occupancy"] for x in aisle_rows] or [0])
    all_waits=[v for vals in waits.values() for v in vals]
    congested=max(aisle_rows,key=lambda x:(x["total_wait_min"],x["wait_events"]),default=None)
    if not capacities and not all_groups: status="NOT_CONFIGURED"
    elif exercised<=0: status="NOT_EXERCISED"
    elif violations: status="FAIL"
    else: status="PASS"
    return {
        "status":status,"controlled_aisles":len(capacities or all_groups),"aisle_entries":int(exercised),
        "lock_requests":int(sum(requests.values())),"lock_waits":len(all_waits),"total_aisle_wait_min":round(sum(all_waits),3),
        "avg_aisle_wait_min":round(statistics.mean(all_waits),3) if all_waits else 0,"p95_aisle_wait_min":round(_pct(all_waits,.95),3),
        "max_aisle_wait_min":round(max(all_waits),3) if all_waits else 0,"max_simultaneous_occupancy":int(max_occ),
        "occupancy_violations":len(violations),"most_congested_aisle":congested.get("aisle") if congested else None,
        "most_congested_aisle_wait_min":congested.get("total_wait_min") if congested else 0,
        "longest_aisle_occupancy_min":round(max([x["longest_occupancy_min"] for x in aisle_rows] or [0]),3),
        "violations":violations[:100],"by_aisle":sorted(aisle_rows,key=lambda x:(x["total_wait_min"],x["entries"]),reverse=True),
        "validator":"independent_event_replay_v1",
    }


def _runtime_run_analytics(session_id: str, session: dict[str, Any]) -> dict[str, Any]:
    rt=session["runtime"]
    ev=list(rt.log)
    summary=rt.summary()
    # For fixed-horizon studies, analytics must use the study boundary rather
    # than "event queue empty" as the denominator. This preserves ending
    # backlog while making throughput/utilization comparable across scenarios.
    makespan=float(session.get("analysis_end_min") or summary.get("simulation_end_minute") or rt.env.now or 0)
    order_release={}; order_complete={}; task_created={}; task_assigned={}; task_complete={}
    task_worker={}; pick_durations=[]; hourly={}
    for e in ev:
        typ=e.get("event") or ""; t=float(e.get("time_min") or 0)
        if typ=="ORDER_RELEASED" and e.get("order_id") is not None:
            order_release[str(e["order_id"])]=t
        elif typ=="ORDER_COMPLETE" and e.get("order_id") is not None:
            order_complete[str(e["order_id"])]=t
        elif typ in {"TASK_CREATED","TASK_RELEASED"} and e.get("task_id") is not None:
            task_created.setdefault(str(e["task_id"]),t)
        elif typ=="TASK_ASSIGNED" and e.get("task_id") is not None:
            tid=str(e["task_id"]); task_assigned[tid]=t; task_worker[tid]=e.get("worker_id")
        elif typ=="TASK_COMPLETE" and e.get("task_id") is not None:
            task_complete[str(e["task_id"])]=t
        elif typ=="PICK_START":
            sec=e.get("service_seconds", e.get("duration_sec"))
            if sec is not None: pick_durations.append(float(sec))
    order_cycles=[order_complete[o]-r for o,r in order_release.items() if o in order_complete]
    task_waits=[task_assigned[x]-c for x,c in task_created.items() if x in task_assigned]
    task_service=[task_complete[x]-a for x,a in task_assigned.items() if x in task_complete]
    hours=max(makespan/60.0,1e-9)
    max_hour=max(0,int(math.ceil(makespan/60.0)))
    backlog=0
    for h in range(max_hour):
        a=h*60; b=(h+1)*60
        released=sum(1 for t in order_release.values() if a <= t < b)
        completed=sum(1 for t in order_complete.values() if a <= t < b)
        backlog=max(0,backlog+released-completed)
        hourly[h]={"hour":h+1,"released":released,"completed":completed,"backlog":backlog}
    workers=[]
    for w in summary.get("worker_summary") or []:
        active=float(w.get("travel_min") or 0)+float(w.get("pick_min") or 0)
        util=(active/makespan*100.0) if makespan>0 else 0
        workers.append({**w,"active_min":round(active,3),"utilization_pct":round(util,2)})
    total_active=float(summary.get("total_worker_active_min") or 0)
    worker_slots=max(1,int(summary.get("pickers") or len(workers) or 1))
    utilization=(total_active/(worker_slots*makespan)*100.0) if makespan>0 else 0
    data_input=(APPLIED_DESIGNER_RUNTIME or {}).get("data_input") or {}
    reconciled=int(data_input.get("task_count") or data_input.get("imported_tasks") or len(order_release))
    excluded=int(data_input.get("excluded_count") or data_input.get("spatial_unresolved_count") or 0)
    executable=int(data_input.get("network_executable_count") or data_input.get("task_count") or reconciled)
    aisle_integrity=_aisle_integrity_from_events(rt,ev,makespan)
    metrics={
        "orders_released":len(order_release),
        "orders_completed":len(order_complete),
        "completion_pct":round((len(order_complete)/len(order_release)*100.0) if order_release else 0,2),
        "orders_per_hour":round(len(order_complete)/hours,3),
        "tasks_completed":len(task_complete),
        "avg_order_cycle_min":round(statistics.mean(order_cycles),3) if order_cycles else 0,
        "median_order_cycle_min":round(statistics.median(order_cycles),3) if order_cycles else 0,
        "p95_order_cycle_min":round(_pct(order_cycles,.95),3),
        "avg_task_wait_min":round(statistics.mean(task_waits),3) if task_waits else 0,
        "p95_task_wait_min":round(_pct(task_waits,.95),3),
        "avg_task_service_min":round(statistics.mean(task_service),3) if task_service else 0,
        "p95_task_service_min":round(_pct(task_service,.95),3),
        "total_distance_ft":round(float(summary.get("total_distance_ft") or 0),2),
        "avg_distance_per_task_ft":round(float(summary.get("total_distance_ft") or 0)/len(task_complete),2) if task_complete else 0,
        "resource_utilization_pct":round(utilization,2),
        "traffic_conflicts":int(summary.get("traffic_conflicts") or 0),
        "traffic_blocked_min":round(float(summary.get("traffic_blocked_minutes") or 0),3),
        "aisle_lock_waits":aisle_integrity["lock_waits"],
        "aisle_wait_min":aisle_integrity["total_aisle_wait_min"],
        "aisle_max_occupancy":aisle_integrity["max_simultaneous_occupancy"],
        "aisle_occupancy_violations":aisle_integrity["occupancy_violations"],
        "avg_pick_dwell_sec":round(statistics.mean(pick_durations),3) if pick_durations else 0,
        "p95_pick_dwell_sec":round(_pct(pick_durations,.95),3),
        "end_backlog":int(list(hourly.values())[-1]["backlog"] if hourly else max(0,len(order_release)-len(order_complete))),
    }
    coverage={
        "wms_rows_reconciled":reconciled,
        "spatial_rows_excluded":excluded,
        "network_rows_executable":executable,
        "network_coverage_pct":round((executable/reconciled*100.0) if reconciled else 0,2),
        "spatial_coverage_pct":round((reconciled/(reconciled+excluded)*100.0) if reconciled+excluded else 0,2),
    }
    scenario=session.get("scenario") or {}
    travel=scenario.get("travel") or {}; picking=scenario.get("picking") or {}; resources=scenario.get("resources") or {}
    data_cfg=scenario.get("data_input") or {}; demand_cfg=scenario.get("demand") or {}
    base_speed=float(travel.get("forklift_base_speed_ft_per_sec") or travel.get("forklift_speed_ft_per_sec") or 0)
    eff=float(travel.get("forklift_efficiency") or 1)
    run_inputs={
        "run_label":session.get("run_label") or f"{int((resources.get('forklift') or {}).get('capacity') or 0)} forklifts · {session.get('data_mode') or 'simulation'}",
        "forklifts":int((resources.get("forklift") or {}).get("capacity") or 0),
        "workload_source":data_cfg.get("source_file") or data_cfg.get("source") or session.get("data_mode"),
        "wms_rows":int(data_cfg.get("task_count") or data_cfg.get("source_task_count") or reconciled),
        "release_mode":(scenario.get("release") or {}).get("mode"),
        "horizon_min":round(makespan,3),
        "operational_parameters":{
            "source":session.get("operational_source") or "Warehouse operations time study",
            "pick_time_sec":float(picking.get("pick_seconds_per_stop") or 0),
            "confirm_time_sec":float(picking.get("confirm_seconds") or 0),
            "align_time_sec":float(picking.get("align_seconds") or 0),
            "sec_per_level":float(picking.get("seconds_per_level") or 0),
            "drop_time_sec":float(picking.get("drop_seconds_per_task") or 0),
            "base_speed_ft_s":round(base_speed,4),
            "base_speed_mph":round(base_speed*3600.0/5280.0,3),
            "efficiency_pct":round(eff*100.0,2),
            "effective_speed_ft_s":round(base_speed*eff,4),
            "handling_efficiency_applied":False,
        },
        "motion":deepcopy(travel.get("motion") or {}),
    }
    return {
        "schema":"warehouse-run-analytics-v1","build_version":BUILD_VERSION,"build_number":BUILD_NUMBER,"session_id":session_id,
        "warehouse_id":session.get("warehouse_id"),"data_mode":session.get("data_mode"),"run_inputs":run_inputs,
        "complete":bool(session.get("analytics_finalized") or not bool(rt.env.q)),
        "completion_reason":session.get("completion_reason") or ("DES_COMPLETE" if not bool(rt.env.q) else "IN_PROGRESS"),
        "simulation_end_min":round(makespan,3),
        "metrics":metrics,"coverage":coverage,"aisle_integrity":aisle_integrity,"hourly":list(hourly.values()),"workers":workers,
        "parking": summary.get("parking") or {},
        "distributions":{
            "order_cycle_min":{"n":len(order_cycles),"avg":metrics["avg_order_cycle_min"],"median":metrics["median_order_cycle_min"],"p95":metrics["p95_order_cycle_min"]},
            "task_wait_min":{"n":len(task_waits),"avg":metrics["avg_task_wait_min"],"p95":metrics["p95_task_wait_min"]},
            "task_service_min":{"n":len(task_service),"avg":metrics["avg_task_service_min"],"p95":metrics["p95_task_service_min"]},
            "pick_dwell_sec":{"n":len(pick_durations),"avg":metrics["avg_pick_dwell_sec"],"p95":metrics["p95_pick_dwell_sec"]},
        },
        "event_count":len(ev),"generated_at":datetime.now().isoformat(),
    }



def _persist_run_analytics(data: dict[str, Any]) -> None:
    try:
        ANALYTICS_RUN_DIR.mkdir(parents=True,exist_ok=True)
        stamp=datetime.now().strftime("%Y%m%dT%H%M%S%f")
        path=ANALYTICS_RUN_DIR/f"run_{stamp}_{str(data.get('session_id') or 'session')[:8]}.json"
        path.write_text(json.dumps(data,indent=2),encoding="utf-8")
        files=sorted(ANALYTICS_RUN_DIR.glob("run_*.json"),key=lambda x:x.stat().st_mtime,reverse=True)
        for old in files[50:]:
            try: old.unlink()
            except Exception: pass
    except Exception:
        pass


def _latest_persisted_run() -> dict[str, Any] | None:
    try:
        files=sorted(ANALYTICS_RUN_DIR.glob("run_*.json"),key=lambda x:x.stat().st_mtime,reverse=True)
        return json.loads(files[0].read_text(encoding="utf-8")) if files else None
    except Exception:
        return None

def _comparison_payload(sim: dict[str, Any], observed: dict[str, Any]) -> dict[str, Any]:
    actual=(observed or {}).get("metrics") or {}
    labels={
        "orders_per_hour":"Throughput (orders/hr)","avg_order_cycle_min":"Avg order cycle (min)","p95_order_cycle_min":"P95 order cycle (min)",
        "avg_task_wait_min":"Avg task wait (min)","p95_task_wait_min":"P95 task wait (min)","avg_distance_per_task_ft":"Avg travel/task (ft)",
        "resource_utilization_pct":"Resource utilization (%)","traffic_blocked_min":"Blocked time (min)","avg_pick_dwell_sec":"Avg pick dwell (sec)",
        "orders_completed":"Orders completed","total_distance_ft":"Total travel (ft)"
    }
    rows=[]; scores=[]
    for key,label in labels.items():
        sv=(sim.get("metrics") or {}).get(key); av=actual.get(key)
        row={"key":key,"label":label,"simulated":sv,"actual":av,"delta":None,"delta_pct":None,"rating":"not_scored"}
        if isinstance(sv,(int,float)) and isinstance(av,(int,float)):
            d=sv-av; dp=(d/av*100.0) if abs(av)>1e-12 else None
            err=abs(dp) if dp is not None else abs(d)
            row.update(delta=round(d,3),delta_pct=round(dp,2) if dp is not None else None,
                       rating="good" if err<=10 else ("watch" if err<=20 else "poor"))
            if dp is not None: scores.append(max(0.0,100.0-abs(dp)))
        rows.append(row)
    return {"rows":rows,"metrics_scored":len(scores),"fidelity_score":round(statistics.mean(scores),1) if scores else None,
            "thresholds":{"good_pct":10,"watch_pct":20},"source":observed.get("source"),"notes":observed.get("notes")}

@app.get("/api/analytics/latest")
def analytics_latest():
    global LATEST_RUN_ANALYTICS
    sid=ACTIVE_LIVE_SESSION_ID
    session=LIVE_SESSIONS.get(sid) if sid else None
    if session:
        LATEST_RUN_ANALYTICS=_runtime_run_analytics(sid,session)
    if not LATEST_RUN_ANALYTICS:
        LATEST_RUN_ANALYTICS=_latest_persisted_run()
    if not LATEST_RUN_ANALYTICS:
        return JSONResponse(status_code=404,content={"error":"No simulation run is available yet. Start a simulation first."})
    result=deepcopy(LATEST_RUN_ANALYTICS)
    result["comparison"]=_comparison_payload(result,OBSERVED_ASIS_BASELINE)
    result["observed_baseline"]=deepcopy(OBSERVED_ASIS_BASELINE)
    return result

@app.post("/api/analytics/observed-baseline")
def save_observed_baseline(req: ObservedBaselineRequest):
    global OBSERVED_ASIS_BASELINE
    clean={}
    for k,v in (req.metrics or {}).items():
        if v in (None,""): continue
        try: clean[str(k)]=float(v)
        except (TypeError,ValueError): pass
    OBSERVED_ASIS_BASELINE={"metrics":clean,"source":req.source,"notes":req.notes,"saved_at":datetime.now().isoformat()}
    try:
        OBSERVED_BASELINE_FILE.parent.mkdir(parents=True,exist_ok=True)
        OBSERVED_BASELINE_FILE.write_text(json.dumps(OBSERVED_ASIS_BASELINE,indent=2),encoding="utf-8")
    except Exception:
        pass
    return {"saved":True,"baseline":OBSERVED_ASIS_BASELINE}

@app.get("/api/analytics/history")
def analytics_history(limit: int = 12):
    rows=[]
    try:
        files=sorted(ANALYTICS_RUN_DIR.glob("run_*.json"),key=lambda x:x.stat().st_mtime,reverse=True)[:max(1,min(int(limit),50))]
        for p in files:
            try:
                d=json.loads(p.read_text(encoding="utf-8")); cmp=_comparison_payload(d,OBSERVED_ASIS_BASELINE)
                rows.append({"generated_at":d.get("generated_at"),"warehouse_id":d.get("warehouse_id"),"data_mode":d.get("data_mode"),
                             "run_inputs":d.get("run_inputs") or {},"metrics":d.get("metrics") or {},"coverage":d.get("coverage") or {},"aisle_integrity":d.get("aisle_integrity") or {},
                             "orders_completed":(d.get("metrics") or {}).get("orders_completed"),"orders_per_hour":(d.get("metrics") or {}).get("orders_per_hour"),
                             "avg_order_cycle_min":(d.get("metrics") or {}).get("avg_order_cycle_min"),"fidelity_score":cmp.get("fidelity_score"),"file":p.name})
            except Exception: pass
    except Exception: pass
    return {"runs":rows}

@app.get("/api/analytics/export")
def export_run_analytics():
    sid=ACTIVE_LIVE_SESSION_ID
    session=LIVE_SESSIONS.get(sid) if sid else None
    data=_runtime_run_analytics(sid,session) if session else LATEST_RUN_ANALYTICS
    if not data: return JSONResponse(status_code=404,content={"error":"No simulation analytics available"})
    out=deepcopy(data); out["build_version"]=BUILD_VERSION; out["build_number"]=BUILD_NUMBER; out["comparison"]=_comparison_payload(out,OBSERVED_ASIS_BASELINE); out["observed_baseline"]=deepcopy(OBSERVED_ASIS_BASELINE)
    return out

class PhysicalInspectRequest(BaseModel):
    path: str
    warehouse: str = "PA2"
    candidate_locations: list[str] = []
    pick_storage_types: list[str] = ["200", "210", "400", "410", "500", "510", "520", "915"]
    movement_types: list[str] = ["601"]
    candidate_source: str = "auto"  # auto | historical | graph
    historical_root: str | None = None
    limit: int = 24

@app.get("/", response_class=HTMLResponse)
def index():
    return INDEX.read_text(encoding="utf-8")

@app.get("/app-nav.js")
def product_navigation_script():
    return FileResponse(Path(__file__).parent / "static" / "app_nav.js", media_type="application/javascript")

# Product-level routes. Legacy prototype URLs remain available as aliases below.
@app.get("/designer")
def product_designer():
    return FileResponse(Path(__file__).parent / "static" / "travel_path_designer.html")

@app.get("/simulation")
def product_simulation():
    return FileResponse(Path(__file__).parent / "static" / "network_simulation.html")

@app.get("/replay", response_class=HTMLResponse)
def product_replay():
    return (Path(__file__).parent / "static" / "padc_hub.html").read_text(encoding="utf-8")

@app.get("/experiments")
def product_experiments():
    return FileResponse(Path(__file__).parent / "static" / "experiment_studio.html")

@app.get("/data", response_class=HTMLResponse)
def product_data():
    # Data / SAP uses the generic warehouse capability hub.
    # Real-WMS reconciliation is additive and does not replace the existing
    # data foundation / replay / spatial / simulation workflow.
    return (Path(__file__).parent / "static" / "padc_hub.html").read_text(encoding="utf-8")


@app.get("/data/reconcile", response_class=HTMLResponse)
def product_data_reconcile():
    return (Path(__file__).parent / "static" / "data_reconcile.html").read_text(encoding="utf-8")

@app.get("/spatial-master")
def product_spatial_master():
    return FileResponse(Path(__file__).parent / "static" / "spatial_master.html")

@app.get("/analytics")
def product_analytics():
    return FileResponse(Path(__file__).parent / "static" / "simulation_analytics.html")

@app.get("/runs")
def product_runs():
    return FileResponse(Path(__file__).parent / "static" / "simulation_runs.html")

@app.get("/api/analytics/run/{filename}")
def analytics_run_detail(filename: str):
    name=Path(filename).name
    if name != filename or not name.startswith("run_") or not name.endswith(".json"):
        return JSONResponse(status_code=400,content={"error":"Invalid run file"})
    p=ANALYTICS_RUN_DIR/name
    if not p.exists(): return JSONResponse(status_code=404,content={"error":"Run not found"})
    try:
        d=json.loads(p.read_text(encoding="utf-8")); d["comparison"]=_comparison_payload(d,OBSERVED_ASIS_BASELINE); return d
    except Exception as exc:
        return JSONResponse(status_code=500,content={"error":str(exc)})

@app.get("/api/build-info")
def api_build_info():
    info=build_info()
    info["data_root"]=str(PERSISTENT_DATA_ROOT)
    return info

@app.get("/api/data-location")
def api_data_location():
    return {
        "data_root":str(PERSISTENT_DATA_ROOT),
        "simulation_runs":str(ANALYTICS_RUN_DIR),
        "observed_baseline":str(OBSERVED_BASELINE_FILE),
        "migration":STATE_MIGRATION_RESULT,
        "test_isolated":bool("pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST")),
    }

@app.get("/api/health")
def health():
    # Keep the legacy API version for compatibility while exposing the product build separately.
    return {"status": "ok", "version": "0.9.0", "build_version": BUILD_VERSION, "build_number": BUILD_NUMBER}


@app.get("/api/sample")
def sample():
    process = {
        "process": {
            "name": "outbound_studio",
            "entity_type": "order",
            "steps": [
                {"id": "seize_picker", "type": "seize", "resource": "picker"},
                {"id": "travel_pick", "type": "travel", "to": "PICK", "distance_ft": 450, "speed_ft_per_sec": 4.0},
                {"id": "pick", "type": "delay", "unit": "seconds",
                 "duration": {"triangular": {"min": 8, "mode": 12, "max": 20}}},
                {"id": "release_picker", "type": "release", "resource": "picker"},
                {"id": "complete", "type": "complete"},
            ]
        }
    }
    scenario = {
        "name": "Studio Baseline",
        "seed": 42,
        "resources": {
            "picker": {"capacity": 10},
            "packer": {"capacity": 5},
            "dock": {"capacity": 2},
        },
        "context": {"walking_speed_ft_per_sec": 4.0, "max_process_steps": 10000},
        "demand": {"entities": 300, "release_window_minutes": 480, "stops": ["BIN-A", "BIN-B", "BIN-C"]},
    }
    return {"process": process, "scenario": scenario}

def compile_graph_process(payload: dict[str, Any]) -> dict[str, Any]:
    """Compile Studio graph format into the DES process DSL.

    v0.4.1 supports:
    - one Start node
    - one or more connected flow nodes
    - Decision nodes with true/false edges
    - loops via explicit edges
    - Complete node

    Graph nodes carry DES step configuration in node["data"].
    """
    if "graph" not in payload:
        return payload

    graph = payload["graph"]
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    edges = graph.get("edges", [])
    starts = [n for n in nodes.values() if n.get("type") == "start"]
    if len(starts) != 1:
        raise ValueError("Process requires exactly one Start node")

    outgoing: dict[str, list[dict[str, Any]]] = {}
    for e in edges:
        outgoing.setdefault(e["source"], []).append(e)

    reachable = set()
    stack = [starts[0]["id"]]
    while stack:
        nid = stack.pop()
        if nid in reachable:
            continue
        reachable.add(nid)
        for e in outgoing.get(nid, []):
            stack.append(e["target"])

    unreachable = [n["id"] for n in nodes.values() if n["id"] not in reachable]
    if unreachable:
        raise ValueError(f"Unreachable nodes: {', '.join(unreachable)}")

    # Convert every non-start node to a DES step, preserving IDs.
    steps = []
    for nid, node in nodes.items():
        if node.get("type") == "start":
            continue
        typ = node.get("type")
        data = dict(node.get("data", {}))
        step = {"id": nid}

        if typ == "activity":
            step["type"] = "delay"
            step["unit"] = data.get("unit", "minutes")
            step["duration"] = data.get("duration", {"fixed": 1})
        elif typ == "seize":
            step["type"] = "seize"
            step["resource"] = data.get("resource", "picker")
        elif typ == "release":
            step["type"] = "release"
            step["resource"] = data.get("resource", "picker")
        elif typ == "travel":
            step["type"] = "travel"
            step["to"] = data.get("to", "PICK")
            step["distance_ft"] = float(data.get("distance_ft", 100))
            step["speed_ft_per_sec"] = float(data.get("speed_ft_per_sec", 4))
        elif typ == "decision":
            outs = outgoing.get(nid, [])
            true_edge = next((e for e in outs if e.get("label") == "true"), None)
            false_edge = next((e for e in outs if e.get("label") == "false"), None)
            if not true_edge or not false_edge:
                raise ValueError(f"Decision '{nid}' requires both true and false connectors")
            step["type"] = "decision"
            step["attribute"] = data.get("attribute", "has_exception")
            step["operator"] = data.get("operator", "==")
            step["value"] = data.get("value", True)
            step["if_true"] = true_edge["target"]
            step["if_false"] = false_edge["target"]
        elif typ in ("receiving", "putaway", "replenishment", "pack", "stage", "load"):
            defaults = {
                "receiving": ("forklift", {"fixed": 5}, "minutes"),
                "putaway": ("forklift", {"fixed": 4}, "minutes"),
                "replenishment": ("forklift", {"fixed": 4}, "minutes"),
                "pack": ("packer", {"triangular": {"min": 2, "mode": 3, "max": 5}}, "minutes"),
                "stage": (None, {"fixed": 1}, "minutes"),
                "load": ("dock", {"triangular": {"min": 5, "mode": 8, "max": 12}}, "minutes"),
            }
            resource, duration, unit = defaults[typ]
            step["type"] = "service"
            step["resource"] = data.get("resource", resource)
            step["duration"] = data.get("duration", duration)
            step["unit"] = data.get("unit", unit)
        elif typ == "pick_tour":
            step["type"] = "pick_tour"
            step["resource"] = data.get("resource", "picker")
            step["stops"] = data.get("stops", "$pick_stops")
            step["picking_strategy"] = data.get("picking_strategy", "as_listed")
            step["distance_per_leg_ft"] = float(data.get("distance_per_leg_ft", 120))
            step["return_distance_ft"] = float(data.get("return_distance_ft", 120))
            step["return_to"] = data.get("return_to", "STAGE")
            step["speed_ft_per_sec"] = float(data.get("speed_ft_per_sec", 4.0))
            step["pick_unit"] = data.get("pick_unit", "seconds")
            step["pick_duration"] = data.get(
                "pick_duration",
                {"triangular": {"min": 8, "mode": 12, "max": 20}}
            )
            step["travel_profile"] = data.get("travel_profile")
            step["start_location"] = data.get("start_location", "DISPATCH")
        elif typ == "complete":
            step["type"] = "complete"
        elif typ == "goto":
            outs = outgoing.get(nid, [])
            if len(outs) != 1:
                raise ValueError(f"Goto '{nid}' requires exactly one outgoing connector")
            step["type"] = "goto"
            step["target"] = outs[0]["target"]
        else:
            raise ValueError(f"Unsupported node type: {typ}")

        steps.append(step)

    # For non-decision, non-complete nodes, graph flow is represented by explicit goto
    # only when next node is not the next emitted step. We order by traversal, then append
    # gotos as required. This allows loops/branches while keeping the existing DSL.
    ordered_ids = []
    seen = set()
    def dfs(nid):
        if nid in seen:
            return
        seen.add(nid)
        if nid != starts[0]["id"]:
            ordered_ids.append(nid)
        for e in outgoing.get(nid, []):
            dfs(e["target"])
    dfs(starts[0]["id"])

    step_map = {s["id"]: s for s in steps}
    ordered = []
    for i, nid in enumerate(ordered_ids):
        s = step_map[nid]
        ordered.append(s)
        if s["type"] in ("decision", "complete", "goto"):
            continue
        outs = outgoing.get(nid, [])
        if len(outs) > 1:
            raise ValueError(f"Node '{nid}' has multiple outgoing connectors but is not a Decision")
        if len(outs) == 1:
            target = outs[0]["target"]
            next_id = ordered_ids[i+1] if i+1 < len(ordered_ids) else None
            if target != next_id:
                ordered.append({"id": f"goto_after_{nid}", "type": "goto", "target": target})

    return {"process": {"name": graph.get("name", "studio_graph"), "entity_type": "order", "steps": ordered}}

def validate_process(payload):
    errors = []
    warnings = []
    try:
        compiled = compile_graph_process(payload)
        model = ProcessModel.from_dict(compiled)
        if not model.steps:
            errors.append("Process has no executable steps")
        if not any(s.type == "complete" for s in model.steps):
            warnings.append("Process has no Complete step")
    except Exception as exc:
        errors.append(str(exc))
        compiled = None
    return {"valid": not errors, "errors": errors, "warnings": warnings, "compiled": compiled}

@app.post("/api/validate")
def validate(req: ValidateRequest):
    return validate_process(req.process)

def run_once(process_dict, scenario):
    compiled = compile_graph_process(process_dict)
    model = ProcessModel.from_dict(compiled)
    sim = Simulation(scenario)
    summary = sim.run(model, generate(scenario))
    waits = [x.get("wait_min", 0) for x in sim.log if x["event"] == "RESOURCE_ACQUIRED"]
    travel = [x.get("distance_ft", 0) for x in sim.log if x["event"] == "TRAVEL_END"]
    segment_travel = [float(x.get("simulated", {}).get("distance_ft", 0) or 0) for x in sim.log if x["event"] == "TRAVEL_SEGMENT_END"]
    summary["events"] = len(sim.log)
    summary["total_travel_ft"] = round(sum(travel) + sum(segment_travel), 2)
    summary["avg_resource_wait_min"] = round(sum(waits)/len(waits), 3) if waits else 0
    travel_end = [x for x in sim.log if x["event"] == "TRAVEL_SEGMENT_END"]
    summary["travel_operating_cost"] = round(sum(float(x.get("simulated", {}).get("operating_cost", 0) or 0) for x in travel_end), 4)
    summary["observed_travel_segments"] = sum(1 for x in travel_end if x.get("observed"))
    summary["event_preview"] = sim.log[:50]
    return summary

@app.post("/api/run")
def run_simulation(req: RunRequest):
    try:
        check = validate_process(req.process)
        if not check["valid"]:
            return JSONResponse(status_code=400, content={"error": "; ".join(check["errors"])})
        return run_once(req.process, req.scenario)
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

@app.post("/api/experiment")
def run_experiment(req: ExperimentRequest):
    rows = []
    try:
        for pickers in req.picker_values[:10]:
            for docks in req.dock_values[:10]:
                scenario = json.loads(json.dumps(req.scenario))
                scenario["name"] = f"P{pickers}-D{docks}"
                scenario["resources"]["picker"]["capacity"] = int(pickers)
                scenario["resources"]["dock"]["capacity"] = int(docks)
                result = run_once(req.process, scenario)
                rows.append({
                    "pickers": pickers,
                    "docks": docks,
                    "entities_completed": result["entities_completed"],
                    "avg_cycle_minutes": result["avg_cycle_minutes"],
                    "simulation_end_minute": result["simulation_end_minute"],
                    "total_travel_ft": result["total_travel_ft"],
                    "avg_resource_wait_min": result["avg_resource_wait_min"],
                })
        return {"runs": rows}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.post("/api/physical/inspect")
def inspect_physical(req: PhysicalInspectRequest):
    try:
        source = req.path
        if source == "reference":
            source = str(Path(__file__).resolve().parents[1] / "config" / "networks" / "reference_warehouse.json")

        net = load_network(source, warehouse=req.warehouse)
        kinds = {}
        for node in net.nodes.values():
            kinds[node.kind] = kinds.get(node.kind, 0) + 1

        graph_rows, storage_counts = graph_pick_catalog(net, req.pick_storage_types)
        graph_recommended = balanced_graph_sample(graph_rows, req.limit)

        spatial_path = ROOT / "config" / "spatial" / "pa2_spatial_model.json"
        floor = (CalibratedWarehouseGeometry(net, load_spatial_model(spatial_path)).layout() if req.warehouse.upper()=="PA2" and spatial_path.exists() else DerivedWarehouseGeometry(net).layout())
        floor_status = "LOADED" if floor.get("loaded") else "FALLBACK"

        # Historical source is inferred from the graph location unless explicitly supplied.
        history_root = Path(req.historical_root) if req.historical_root else infer_history_root(source)
        historical_rows = []
        historical_info = {"available": False, "reason": "Historical source not requested"}
        source_mode = (req.candidate_source or "auto").strip().lower()

        if source_mode not in {"auto", "historical", "graph"}:
            raise ValueError("candidate_source must be auto, historical, or graph")

        # The bundled reference warehouse intentionally stays graph-driven.
        if req.path != "reference" and source_mode in {"auto", "historical"} and history_root:
            historical_rows, historical_info = historical_outbound_pick_catalog(
                net, history_root, req.pick_storage_types, req.movement_types
            )

        if source_mode == "historical" and not historical_info.get("available"):
            raise ValueError(historical_info.get("reason", "Historical outbound pick data is unavailable"))

        if historical_rows and source_mode in {"auto", "historical"}:
            recommended = [x["location"] for x in historical_rows[:max(1, min(int(req.limit or 24), 200))]]
            candidate_source_used = "historical_outbound_picks"
        else:
            recommended = graph_recommended
            candidate_source_used = "physical_graph"

        current = [str(x).strip() for x in req.candidate_locations if str(x).strip()]
        check = net.validate_locations(current) if current else {"valid": True, "resolved": {}, "missing": [], "ambiguous": []}

        # Normalize every valid current entry to an unambiguous business identity.
        valid_current = []
        for original, canonical in check.get("resolved", {}).items():
            node = net.nodes.get(canonical)
            identity = business_location_id(node) if node else original
            if identity not in valid_current:
                valid_current.append(identity)

        target = max(len(current), min(12, max(1, min(int(req.limit or 24), 200)))) if current else min(12, max(1, min(int(req.limit or 24), 200)))
        sanitized = list(dict.fromkeys(valid_current))
        for location in recommended:
            if len(sanitized) >= target:
                break
            if location not in sanitized:
                sanitized.append(location)

        return {
            "valid": True,
            "path": str(source),
            "nodes": len(net.nodes),
            "edges": len(net.edges),
            "node_kinds": kinds,
            "logical_anchors": getattr(net, "logical_anchors", {}),
            "floor_geometry_status": floor_status,
            "floor_geometry_counts": floor.get("counts", {}),
            "floor_geometry_bounds": floor.get("bounds"),
            "floor_geometry_fidelity": floor.get("fidelity", "UNKNOWN"),
            "available_pick_bins": len(graph_rows),
            "pick_bins_by_storage_type": storage_counts,
            "candidate_source_used": candidate_source_used,
            "historical": historical_info,
            "recommended_pick_locations": recommended,
            "graph_recommended_pick_locations": graph_recommended,
            "candidate_validation": check,
            "sanitized_candidate_locations": sanitized,
        }
    except Exception as exc:
        return JSONResponse(status_code=400, content={"valid": False, "error": str(exc)})




def _parse_tabular_bytes(raw: bytes, filename: str) -> list[dict[str, Any]]:
    import csv, io
    ext=Path(filename).suffix.lower()
    if ext == ".xlsx":
        from openpyxl import load_workbook
        wb=load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws=wb.active
        values=list(ws.iter_rows(values_only=True))
        if not values:
            return []
        headers=[str(v or "").strip() for v in values[0]]
        return [dict(zip(headers,row)) for row in values[1:] if any(v is not None and str(v).strip() for v in row)]
    if ext in {".csv", ".txt"}:
        text=raw.decode("utf-8-sig")
        return list(csv.DictReader(io.StringIO(text)))
    raise ValueError("Use a .csv or .xlsx WMS bin-master file")

@app.post("/api/spatial-master/infer")
async def spatial_master_infer(request: Request, filename: str = "LAGP.csv", source_system: str = "SAP"):
    """Infer WMS storage structure without requiring physical X/Y coordinates."""
    try:
        raw=await request.body()
        rows=_parse_tabular_bytes(raw, filename)
        master=infer_spatial_master(rows, source_system=source_system)
        return master
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/rules/propose")
async def spatial_master_rules_propose(request: Request):
    try:
        body=await request.json()
        return propose_spatial_rule_profile(body.get("master") or {}, body.get("user_rules") or "", body.get("profile_name") or "")
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/rules/apply")
async def spatial_master_rules_apply(request: Request):
    try:
        body=await request.json()
        return apply_spatial_rule_profile(body.get("master") or {}, body.get("profile") or {}, confirmed=bool(body.get("confirmed",False)))
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/rules/exception")
async def spatial_master_rules_exception(request: Request):
    try:
        body=await request.json()
        profile=classify_spatial_exception(body.get("profile") or {}, body.get("exception_id") or "", body.get("classification") or "", body.get("physical_behavior") or "USER_PLACE", body.get("notes") or "")
        return profile
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/rules/prompt")
async def spatial_master_rules_prompt(request: Request):
    try:
        body=await request.json()
        return {"prompt_context":build_rule_prompt_context(body.get("profile") or {})}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/hierarchy")
async def spatial_master_hierarchy(request: Request):
    try:
        body=await request.json()
        master=body.get("master") or {}
        strategy=str(body.get("zone_strategy") or "AUTO")
        return build_layout_hierarchy(master, strategy)
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.get("/api/spatial-master/storage-profile/presets")
async def spatial_master_storage_profile_presets():
    return {"presets":RACK_PROFILE_PRESETS}

@app.post("/api/spatial-master/storage-profile/apply")
async def spatial_master_storage_profile_apply(request: Request):
    try:
        body=await request.json()
        return apply_storage_profile(body.get("master") or {}, body.get("selector") or {}, body.get("profile") or {})
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})


@app.post("/api/spatial-master/aisle-profile/apply")
async def spatial_master_aisle_profile_apply(request: Request):
    try:
        body=await request.json()
        return apply_aisle_profile(body.get("master") or {}, body.get("selector") or {}, body.get("profile") or {})
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/designer-mapping")
async def spatial_master_designer_mapping(request: Request):
    try:
        master=await request.json()
        rows=designer_mapping_rows(master)
        return {"rows":rows,"count":len(rows)}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})


@app.post("/api/spatial-master/block/plan")
async def spatial_master_block_plan(request: Request):
    try:
        body=await request.json()
        return build_zone_block_plan(body.get("master") or {}, body.get("selector") or {}, body.get("aisle_model","INDIVIDUAL"), body.get("pair_side_rule","ODD_RIGHT_EVEN_LEFT"))
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)

@app.post("/api/spatial-master/block/generate")
async def spatial_master_block_generate(request: Request):
    try:
        body=await request.json()
        return generate_zone_block_anchors(
            body.get("master") or {}, body.get("selector") or {},
            body.get("first_start"), body.get("first_end"), body.get("last_start"), body.get("last_end"),
            aisle_model=body.get("aisle_model","INDIVIDUAL"), pair_side_rule=body.get("pair_side_rule","ODD_RIGHT_EVEN_LEFT"),
            reverse_sequence=bool(body.get("reverse_sequence",False)), rack_face_offset=float(body.get("rack_face_offset",12)),
            level_height=float(body.get("level_height",4)), confirmed=bool(body.get("confirmed",False))
        )
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)

@app.post("/api/spatial-master/layout-evidence/analyze")
async def spatial_master_layout_evidence_analyze(request: Request):
    try:
        data=await request.body()
        q=request.query_params
        crop=None
        if all(k in q for k in ("x1","y1","x2","y2")):
            crop={k:float(q[k]) for k in ("x1","y1","x2","y2")}
        return analyze_layout_labels(data, crop=crop)
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)

@app.post("/api/spatial-master/layout-evidence/reconcile")
async def spatial_master_layout_evidence_reconcile(request: Request):
    try:
        body=await request.json()
        return reconcile_layout_aisles(body.get("detections") or [], body.get("wms_aisles") or [], body.get("zone"))
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)

@app.post("/api/spatial-master/layout-evidence/plan")
async def spatial_master_layout_evidence_plan(request: Request):
    try:
        body=await request.json()
        return build_drawing_guided_aisle_plan(body.get("reconciliation") or {}, body.get("modules") or [], body.get("region"))
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)

@app.post("/api/spatial-master/modules/build")
async def spatial_master_modules_build(request: Request):
    try:
        body=await request.json()
        return build_aisle_modules(body.get("master") or {}, body.get("selector") or {}, body.get("aisle_model","INDIVIDUAL"), body.get("pair_side_rule","ODD_RIGHT_EVEN_LEFT"))
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)

@app.post("/api/spatial-master/modules/place")
async def spatial_master_modules_place(request: Request):
    try:
        body=await request.json()
        return {"anchor":module_anchor(body.get("module") or {}, body.get("start"), body.get("end"), confirmed=bool(body.get("confirmed",False)), layout_evidence=body.get("layout_evidence") or {})}
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)

@app.post("/api/spatial-master/layout/validate")
async def spatial_master_layout_validate(request: Request):
    try:
        body=await request.json()
        return validate_layout_anchors(body.get("master") or {}, body.get("anchors") or [])
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/layout/apply")
async def spatial_master_layout_apply(request: Request):
    try:
        body=await request.json()
        mapped=apply_layout_mapping(
            body.get("master") or {},
            body.get("anchors") or [],
            default_face_offset=float(body.get("default_face_offset",3.0)),
            default_level_height=float(body.get("default_level_height",4.0)),
            merge_existing=bool(body.get("merge_existing",True)),
        )
        return mapped
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/designer-handoff")
async def spatial_master_designer_handoff(request: Request):
    try:
        master=await request.json()
        return build_designer_handoff(master)
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/designer-project")
async def spatial_master_designer_project(request: Request):
    try:
        body=await request.json()
        if isinstance(body,dict) and "master" in body:
            master=body.get("master") or {}
            canvas=body.get("canvas") or {}
            background=body.get("background")
            ftpp=float(body.get("feet_per_px") or canvas.get("feet_per_px") or ((master.get("spatial_calibration") or {}).get("feet_per_px")) or 1.0)
            return build_designer_project(master,feet_per_px=ftpp,
                canvas_width_px=canvas.get("width_px"),canvas_height_px=canvas.get("height_px"),background=background)
        return build_designer_project(body)
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/spatial-master/designer-project/handoff")
async def spatial_master_designer_project_handoff(request: Request):
    """Compile and stage a large Designer project server-side for one-time browser pickup.

    This avoids browser localStorage/sessionStorage quotas when the project embeds
    a background image and thousands of WMS bins.
    """
    try:
        body=await request.json()
        if not isinstance(body,dict) or "master" not in body:
            raise ValueError("Spatial Master handoff requires a master payload")
        master=body.get("master") or {}
        canvas=body.get("canvas") or {}
        background=body.get("background")
        ftpp=float(body.get("feet_per_px") or canvas.get("feet_per_px") or ((master.get("spatial_calibration") or {}).get("feet_per_px")) or 1.0)
        project=build_designer_project(master,feet_per_px=ftpp,
            canvas_width_px=canvas.get("width_px"),canvas_height_px=canvas.get("height_px"),background=background)
        # AI Spatial Builder owns the authoritative WMS bin master. Persist it here,
        # before Designer opens, so Data/SAP never depends on Designer/browser state.
        global CURRENT_DESIGNER_SPATIAL_CONTEXT
        CURRENT_DESIGNER_SPATIAL_CONTEXT=_compact_designer_spatial_context(project)
        if CURRENT_DESIGNER_SPATIAL_CONTEXT:
            CURRENT_DESIGNER_SPATIAL_CONTEXT["source"]="ai_spatial_builder"
            CURRENT_DESIGNER_SPATIAL_CONTEXT["updated_at"]=datetime.now().isoformat()
            _persist_spatial_context(CURRENT_DESIGNER_SPATIAL_CONTEXT)
        token=uuid.uuid4().hex
        DESIGNER_PROJECT_HANDOFFS[token]=project
        # Bound memory in a long-running local Studio session. Oldest staged projects
        # are disposable because each handoff token is intended for one-time use.
        while len(DESIGNER_PROJECT_HANDOFFS)>8:
            DESIGNER_PROJECT_HANDOFFS.pop(next(iter(DESIGNER_PROJECT_HANDOFFS)))
        return {"token":token,"summary":(project.get("spatial_compilation") or {}).get("summary") or {}}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

def _persist_spatial_context(context: dict[str, Any] | None) -> None:
    if not isinstance(context, dict):
        return
    SPATIAL_CONTEXT_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp=SPATIAL_CONTEXT_STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(context, separators=(",",":")), encoding="utf-8")
    tmp.replace(SPATIAL_CONTEXT_STATE_FILE)

def _load_spatial_context() -> dict[str, Any] | None:
    global CURRENT_DESIGNER_SPATIAL_CONTEXT
    if isinstance(CURRENT_DESIGNER_SPATIAL_CONTEXT, dict):
        return CURRENT_DESIGNER_SPATIAL_CONTEXT
    try:
        if SPATIAL_CONTEXT_STATE_FILE.exists():
            c=json.loads(SPATIAL_CONTEXT_STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(c,dict) and int(c.get("spatial_bins") or 0)>0:
                CURRENT_DESIGNER_SPATIAL_CONTEXT=c
                return c
    except Exception:
        pass
    return None

def _compact_designer_spatial_context(project: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(project,dict) or not project.get("warehouses"):
        return None
    warehouses=project.get("warehouses") or []
    active_id=project.get("active_warehouse_id")
    warehouse=next((w for w in warehouses if w.get("id")==active_id),warehouses[0] if warehouses else None)
    if not isinstance(warehouse,dict):
        return None
    layout=warehouse.get("layout") or {}
    compact_racks=[];bin_count=0
    for rack in layout.get("racks") or []:
        bins=[]
        for b in rack.get("bins") or []:
            bins.append({k:b.get(k) for k in ("id","bin_name","generated_name","location_id","warehouse_number","storage_type","physical_aisle_id","access_node_id","wms_aisle","wms_bay","wms_level")})
        if bins:
            compact_racks.append({"id":rack.get("id"),"name":rack.get("name"),"storage_type":rack.get("storage_type"),"physical_aisle_id":rack.get("physical_aisle_id"),"bins":bins})
            bin_count+=len(bins)
    if not bin_count:
        return None
    return {"warehouse_id":warehouse.get("id"),"warehouse_name":warehouse.get("name") or "Warehouse","spatial_bins":bin_count,"layout":{"racks":compact_racks},"source":"designer_server_context"}

@app.get("/api/spatial-master/designer-project/handoff/{token}")
def get_spatial_master_designer_project_handoff(token: str):
    global CURRENT_DESIGNER_SPATIAL_CONTEXT
    project=DESIGNER_PROJECT_HANDOFFS.pop(token,None)
    if project is None:
        return JSONResponse(status_code=404, content={"error":"Designer handoff token was not found or was already consumed"})
    if _load_spatial_context() is None:
        CURRENT_DESIGNER_SPATIAL_CONTEXT=_compact_designer_spatial_context(project)
        if CURRENT_DESIGNER_SPATIAL_CONTEXT:
            CURRENT_DESIGNER_SPATIAL_CONTEXT["source"]="designer_server_context"
            _persist_spatial_context(CURRENT_DESIGNER_SPATIAL_CONTEXT)
    return project

@app.post("/api/designer/current-spatial-context")
async def set_designer_current_spatial_context(request: Request):
    global CURRENT_DESIGNER_SPATIAL_CONTEXT
    try:
        body=await request.json()
        package=body.get("package") if isinstance(body,dict) and "package" in body else body
        if not isinstance(package,dict) or not ((package.get("layout") or {}).get("racks")):
            raise ValueError("Designer spatial context has no rack/bin master")
        bins=sum(len(r.get("bins") or []) for r in ((package.get("layout") or {}).get("racks") or []))
        if bins<=0: raise ValueError("Designer spatial context contains no WMS bins")
        existing=_load_spatial_context()
        if not isinstance(existing,dict) or bins>=int(existing.get("spatial_bins") or 0):
            CURRENT_DESIGNER_SPATIAL_CONTEXT={"warehouse_id":package.get("warehouse_id"),"warehouse_name":package.get("warehouse_name") or "Warehouse","spatial_bins":bins,"layout":{"racks":((package.get("layout") or {}).get("racks") or [])},"source":"designer_client_sync","updated_at":datetime.now().isoformat()}
            _persist_spatial_context(CURRENT_DESIGNER_SPATIAL_CONTEXT)
        c=_load_spatial_context() or {}
        return {"status":"synced","warehouse_id":c.get("warehouse_id"),"warehouse_name":c.get("warehouse_name"),"spatial_bins":c.get("spatial_bins",0),"source":c.get("source")}
    except Exception as exc:
        return JSONResponse(status_code=400,content={"error":str(exc)})

@app.get("/api/designer/current-spatial-context")
def get_designer_current_spatial_context():
    c=_load_spatial_context()
    if not isinstance(c,dict): return {"available":False}
    return {"available":True,"warehouse_id":c.get("warehouse_id"),"warehouse_name":c.get("warehouse_name"),"spatial_bins":c.get("spatial_bins",0),"source":c.get("source")}

@app.post("/api/spatial-master/layout/rows")
async def spatial_master_layout_rows(request: Request):
    try:
        master=await request.json()
        rows=spatial_mapping_rows(master)
        return {"rows":rows,"count":len(rows)}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

class DesignerRuntimeRequest(BaseModel):
    package: dict[str, Any]

def _excel_date_value(v):
    if v is None or v == "": return None
    if isinstance(v, datetime): return v.date().isoformat()
    try:
        if isinstance(v, (int,float)):
            return (datetime(1899,12,30)+timedelta(days=float(v))).date().isoformat()
    except Exception:
        pass
    text=str(v).strip()
    for fmt in ("%Y-%m-%d","%m/%d/%Y","%m/%d/%y","%Y%m%d"):
        try:return datetime.strptime(text,fmt).date().isoformat()
        except Exception:pass
    return text or None

def _excel_time_value(v):
    if v is None or v == "": return None
    if isinstance(v, datetime): return v.time().replace(microsecond=0).isoformat()
    try:
        if isinstance(v,(int,float)):
            sec=round((float(v)%1)*86400)%86400
            return f"{sec//3600:02d}:{(sec%3600)//60:02d}:{sec%60:02d}"
    except Exception:
        pass
    text=str(v).strip()
    for fmt in ("%H:%M:%S","%H:%M"):
        try:return datetime.strptime(text,fmt).time().isoformat()
        except Exception:pass
    return text or None

def _combine_iso(date_value, time_value):
    if not date_value or not time_value:return None
    try:return datetime.fromisoformat(f"{date_value}T{time_value}").isoformat()
    except Exception:return None

def _parse_wm_workload_bytes(raw: bytes, filename: str):
    ext=Path(filename).suffix.lower()
    if ext==".xlsx":
        from openpyxl import load_workbook
        wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True);ws=wb.active
        values=list(ws.iter_rows(values_only=True))
        if not values:return {"filename":filename,"rows":[],"count":0,"columns":{}}
        headers=[str(v or "").strip() for v in values[0]]
        body_rows=[list(row) for row in values[1:] if any(v is not None and str(v).strip() for v in row)]
    elif ext==".csv":
        values=list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        if not values:return {"filename":filename,"rows":[],"count":0,"columns":{}}
        headers=[str(v or "").strip() for v in values[0]]
        body_rows=[list(row) for row in values[1:] if any(str(v or "").strip() for v in row)]
    else: raise ValueError("Use a .csv or .xlsx SAP WM extract")
    def hnorm(v):return re.sub(r"\s+"," ",str(v or "").strip().lower().replace("_"," ").replace(".",""))
    hn=[hnorm(x) for x in headers]
    def first(*aliases):
        aa={hnorm(x) for x in aliases}
        for i,h in enumerate(hn):
            if h in aa:return i
        return None
    def prior_type(target_idx,direct_alias):
        direct=first(direct_alias)
        if direct is not None:return direct
        if target_idx is None:return None
        for i in range(target_idx-1,max(-1,target_idx-4),-1):
            if hn[i] in {"typ","type","storage type"}:return i
        return None
    src_bin_i=first("VLPLA","Source Bin","Source storage bin")
    dst_bin_i=first("NLPLA","Dest Bin","Destination Bin","destination storage bin")
    src_type_i=prior_type(src_bin_i,"VLTYP");dst_type_i=prior_type(dst_bin_i,"NLTYP")
    idx={
      "warehouse":first("LGNUM","WhN","Warehouse","Warehouse Number"),"to_number":first("TANUM","TO Number","Transfer Order"),
      "item":first("TAPOS","Item","TO Item"),"movement_type":first("BWLVS","MTy","WM Movement Type"),"material":first("MATNR","Material"),
      "source_storage_type":src_type_i,"source_bin":src_bin_i,"destination_storage_type":dst_type_i,"destination_bin":dst_bin_i,
      "delivery":first("Delivery","VBELN","Document"),"created_date":first("BDATU","Created","Creation Date","TO Creation Date"),
      "created_time":first("BZEIT","Created Time","Creation Time","TO Creation Time"),"confirm_date":first("QDATU","Conf.dt.","Conf Date","Confirmation Date"),
      "confirm_time":first("QZEIT","Conf.t.","Conf Time","Confirmation Time")}
    if idx["source_bin"] is None and idx["destination_bin"] is None:raise ValueError("Could not identify SAP WM source/destination bin columns (expected VLPLA/Source Bin and/or NLPLA/Dest. Bin)")
    def value(row,i):
        if i is None or i>=len(row):return ""
        v=row[i]
        if v is None:return ""
        if isinstance(v,float) and v.is_integer():return str(int(v))
        return str(v).strip()
    rows=[]
    for row in body_rows:
        rec={k:value(row,i) for k,i in idx.items() if k not in {"created_date","created_time","confirm_date","confirm_time"}}
        if not rec.get("source_bin") and not rec.get("destination_bin"):continue
        cd=_excel_date_value(row[idx["created_date"]]) if idx["created_date"] is not None and idx["created_date"]<len(row) else None
        ct=_excel_time_value(row[idx["created_time"]]) if idx["created_time"] is not None and idx["created_time"]<len(row) else None
        qd=_excel_date_value(row[idx["confirm_date"]]) if idx["confirm_date"] is not None and idx["confirm_date"]<len(row) else None
        qt=_excel_time_value(row[idx["confirm_time"]]) if idx["confirm_time"] is not None and idx["confirm_time"]<len(row) else None
        rec.update({"created_date":cd or "","created_time":ct or "","created_datetime":_combine_iso(cd,ct) or "","confirm_date":qd or "","confirm_time":qt or "","confirm_datetime":_combine_iso(qd,qt) or ""})
        rows.append(rec)
    return {"filename":filename,"rows":rows,"count":len(rows),"columns":{k:(headers[i] if i is not None else None) for k,i in idx.items()}}

def _wm_norm(v):return re.sub(r"\s+","",str(v or "").strip().upper())
def _wm_loose(v):return re.sub(r"[^A-Z0-9]","",_wm_norm(v))

def _runtime_spatial_index(package):
    by_bin={};by_loose={}
    for rack in ((package or {}).get("layout") or {}).get("racks") or []:
        for b in rack.get("bins") or []:
            name=_wm_norm(b.get("bin_name") or b.get("generated_name"));
            if not name:continue
            rec={"bin":name,"storage_type":str(b.get("storage_type") or ""),"physical_aisle_id":str(b.get("physical_aisle_id") or rack.get("physical_aisle_id") or ""),"access_node_id":str(b.get("access_node_id") or ""),"wms_aisle":b.get("wms_aisle"),"wms_bay":b.get("wms_bay"),"wms_level":b.get("wms_level")}
            by_bin.setdefault(name,[]).append(rec);by_loose.setdefault(_wm_loose(name),[]).append(rec)
    return by_bin,by_loose

def _suggest_spatial_bin(source_bin, storage_type, by_bin):
    b=_wm_norm(source_bin);st=str(storage_type or "")
    if not b:return None
    if any(x in b for x in ("HOLD","STAGE","DOCK","PACK")) or "$" in b:
        return {"classification":"SPECIAL_LOCATION","message":"Looks like a logical/special WM location; model it as an operational area rather than forcing a rack-bin match.","confidence":0.98}
    candidates=[]
    for name,recs in by_bin.items():
        if name[:1]!=b[:1]:continue
        for rec in recs:
            bonus=.08 if st and rec.get("storage_type")==st else 0
            score=difflib.SequenceMatcher(None,b,name).ratio()+bonus
            if score>=.78:candidates.append((score,rec))
    if not candidates:return None
    score,rec=max(candidates,key=lambda x:x[0]);score=min(0.99,score)
    return {"classification":"POSSIBLE_BIN_MATCH","suggested_bin":rec["bin"],"suggested_storage_type":rec["storage_type"],"suggested_access_node_id":rec["access_node_id"],"suggested_physical_aisle_id":rec["physical_aisle_id"],"confidence":round(score,3),"message":"AI-assisted candidate based on WMS bin grammar, similarity, zone and storage-type context. Review before accepting."}

def _reconcile_wm_rows(rows, package, filename="wm_extract"):
    by_bin,by_loose=_runtime_spatial_index(package);details=[];resolved=0;source_required=0
    for r in rows:
        b=_wm_norm(r.get("source_bin"));st=str(r.get("source_storage_type") or "")
        d=dict(r);d.update({"source_resolved":False,"source_status":"NO_SOURCE_BIN","source_spatial_bin":"","source_spatial_storage_type":"","source_physical_aisle_id":"","source_access_node_id":"","ai_suggestion":None})
        if b:
            source_required+=1;matches=by_bin.get(b) or []
            if matches:
                match=next((x for x in matches if not st or x.get("storage_type")==st),matches[0]);d.update({"source_resolved":True,"source_status":"EXACT_MATCH" if (not st or match.get("storage_type")==st) else "STORAGE_TYPE_MISMATCH","source_spatial_bin":match["bin"],"source_spatial_storage_type":match["storage_type"],"source_physical_aisle_id":match["physical_aisle_id"],"source_access_node_id":match["access_node_id"]});resolved+=1
            else:
                loose=by_loose.get(_wm_loose(b)) or []
                if loose:
                    match=loose[0];d.update({"source_status":"NAMING_MISMATCH","ai_suggestion":{"classification":"NORMALIZED_EXACT_MATCH","suggested_bin":match["bin"],"suggested_storage_type":match["storage_type"],"suggested_access_node_id":match["access_node_id"],"suggested_physical_aisle_id":match["physical_aisle_id"],"confidence":0.99,"message":"Same WMS identity after punctuation/spacing normalization. Review before accepting."}})
                else:d["source_status"]="MISSING_FROM_SPATIAL";d["ai_suggestion"]=_suggest_spatial_bin(b,st,by_bin)
        details.append(d)
    # Use actual confirmation timing as replay release proxy when explicit TO creation time is unavailable.
    timestamps=[]
    for d in details:
        ts=d.get("created_datetime") or d.get("confirm_datetime")
        if ts:
            try:timestamps.append(datetime.fromisoformat(ts))
            except Exception:pass
    origin=min(timestamps) if timestamps else None
    basis="TO creation timestamp" if any(d.get("created_datetime") for d in details) else "confirmation timestamp proxy"
    for d in details:
        ts=d.get("created_datetime") or d.get("confirm_datetime")
        try:d["release_min"]=max(0.0,(datetime.fromisoformat(ts)-origin).total_seconds()/60.0) if origin and ts else 0.0
        except Exception:d["release_min"]=0.0
    counts={}
    for d in details:counts[d["source_status"]]=counts.get(d["source_status"],0)+1
    return {"schema":"wm-spatial-reconciliation-v2","build_version":BUILD_VERSION,"build_number":BUILD_NUMBER,"source_file":filename,"rows":len(details),"source_required":source_required,"source_resolved":resolved,"source_unresolved":source_required-resolved,"source_resolved_pct":resolved/source_required if source_required else 1.0,"source_status_counts":counts,"release_time_basis":basis,"applied_warehouse_id":package.get("warehouse_id"),"applied_warehouse_name":package.get("warehouse_name"),"details":details}

@app.post("/api/designer/wm-workload/parse")
async def parse_wm_workload(request: Request, filename: str = "wm_extract.xlsx"):
    try:return _parse_wm_workload_bytes(await request.body(),filename)
    except Exception as exc:return JSONResponse(status_code=400,content={"error":str(exc)})

@app.get("/api/data/sap/context")
def data_sap_context():
    p=APPLIED_DESIGNER_RUNTIME
    ready=DATA_SAP_STATE.get("ready_wms_data")
    selected=DATA_SAP_STATE.get("selected_mode") or "generated"
    if p is not None:
        # Runtime package owns the execution copy, but Data/SAP readiness is prepared independently.
        di=p.get("data_input") or ({"mode":"real_wms", **ready} if selected=="real_wms" and ready else {"mode":"generated","ready":True})
        bins=sum(len(r.get("bins") or []) for r in ((p.get("layout") or {}).get("racks") or []))
        return {"applied":True,"warehouse_id":p.get("warehouse_id"),"warehouse_name":p.get("warehouse_name"),"applied_at":p.get("applied_at"),"spatial_bins":bins,"selected_mode":selected,"data_input":{k:v for k,v in di.items() if k!="workload"},"real_wms_ready":({k:v for k,v in ready.items() if k!="workload"} if isinstance(ready,dict) else None)}
    return {"applied":False,"selected_mode":selected,"data_input":{"mode":selected,"ready":selected=="generated"},"real_wms_ready":({k:v for k,v in ready.items() if k!="workload"} if isinstance(ready,dict) else None)}

@app.post("/api/data/sap/reconcile-current")
async def data_sap_reconcile_current(request: Request):
    """Reconcile parsed WM rows against the authoritative current Designer/Spatial context."""
    try:
        body=await request.json();rows=body.get("rows") or [];filename=str(body.get("filename") or "wm_extract.xlsx")
        package=_load_spatial_context()
        if not isinstance(package,dict) or not ((package.get("layout") or {}).get("racks")):
            raise ValueError("No authoritative AI Spatial Builder context is available. Build or open the Spatial Master first.")
        return _reconcile_wm_rows(rows,package,filename)
    except Exception as exc:
        return JSONResponse(status_code=400,content={"error":str(exc)})

@app.post("/api/data/sap/reconcile-context")
async def data_sap_reconcile_context(request: Request):
    """Reconcile parsed WM rows against the current Designer/Spatial warehouse before runtime apply."""
    try:
        body=await request.json()
        rows=body.get("rows") or []
        package=body.get("package") or {}
        filename=str(body.get("filename") or "wm_extract.xlsx")
        if not isinstance(package,dict) or not ((package.get("layout") or {}).get("racks")):
            raise ValueError("Current Designer/Spatial warehouse has no rack/bin master. Build or load the Spatial model first.")
        return _reconcile_wm_rows(rows,package,filename)
    except Exception as exc:
        return JSONResponse(status_code=400,content={"error":str(exc)})

@app.post("/api/data/sap/reconcile")
async def data_sap_reconcile(request: Request, filename: str = "wm_extract.xlsx"):
    # Backward-compatible runtime-context path. The Data/SAP UI now normally uses reconcile-context.
    if APPLIED_DESIGNER_RUNTIME is None:return JSONResponse(status_code=409,content={"error":"No applied warehouse. Use Data / SAP with the current Designer project, or apply a warehouse first."})
    try:
        parsed=_parse_wm_workload_bytes(await request.body(),filename)
        return _reconcile_wm_rows(parsed["rows"],APPLIED_DESIGNER_RUNTIME,filename)
    except Exception as exc:return JSONResponse(status_code=400,content={"error":str(exc)})

@app.post("/api/data/sap/ready")
async def data_sap_ready(request: Request):
    global APPLIED_DESIGNER_RUNTIME, LATEST_WMS_NETWORK_DIAGNOSTIC
    try:
        body=await request.json();rec=body.get("reconciliation") or {};accepted=set(_wm_norm(x) for x in (body.get("accepted_suggestions") or []));allow_partial=bool(body.get("allow_partial"))
        workload=[];excluded=[]
        for d in rec.get("details") or []:
            row=dict(d);ok=bool(row.get("source_resolved"));
            if not ok and _wm_norm(row.get("source_bin")) in accepted and (row.get("ai_suggestion") or {}).get("suggested_access_node_id"):
                s=row["ai_suggestion"];row.update({"source_resolved":True,"source_status":"AI_SUGGESTION_ACCEPTED","source_spatial_bin":s.get("suggested_bin",""),"source_spatial_storage_type":s.get("suggested_storage_type",""),"source_access_node_id":s.get("suggested_access_node_id",""),"source_physical_aisle_id":s.get("suggested_physical_aisle_id","")});ok=True
            if ok and row.get("source_access_node_id"):workload.append({k:row.get(k) for k in ("warehouse","to_number","item","movement_type","material","source_storage_type","source_bin","destination_storage_type","destination_bin","delivery","release_min","source_spatial_bin","source_spatial_storage_type","source_physical_aisle_id","source_access_node_id","source_status")})
            else:excluded.append({"source_bin":row.get("source_bin"),"status":row.get("source_status"),"to_number":row.get("to_number")})
        if excluded and not allow_partial:raise ValueError(f"{len(excluded)} WMS task rows are still unresolved. Resolve them or explicitly choose 'Run resolved tasks only'.")
        if not workload:raise ValueError("No spatially executable WMS tasks remain after reconciliation.")
        max_release=max(float(x.get("release_min") or 0) for x in workload)
        ready={"mode":"real_wms","ready":True,"source_file":rec.get("source_file"),"reconciled_at":datetime.now().isoformat(),"release_time_basis":rec.get("release_time_basis"),"task_count":len(workload),"excluded_count":len(excluded),"resolved_pct":rec.get("source_resolved_pct",0),"warehouse_id":rec.get("applied_warehouse_id"),"warehouse_name":rec.get("applied_warehouse_name"),"workload":workload,"max_release_min":max_release}
        DATA_SAP_STATE["ready_wms_data"]=ready
        DATA_SAP_STATE["selected_mode"]="real_wms"
        if APPLIED_DESIGNER_RUNTIME is not None and (not ready.get("warehouse_id") or ready.get("warehouse_id")==APPLIED_DESIGNER_RUNTIME.get("warehouse_id")):
            APPLIED_DESIGNER_RUNTIME["ready_wms_data"]=ready
            APPLIED_DESIGNER_RUNTIME["data_input"]=ready
        return {"status":"ready","data_input":{k:v for k,v in ready.items() if k!="workload"}}
    except Exception as exc:return JSONResponse(status_code=400,content={"error":str(exc)})

@app.post("/api/data/source")
async def data_source_select(request: Request):
    global APPLIED_DESIGNER_RUNTIME
    body=await request.json();mode=str(body.get("mode") or "generated")
    if mode=="generated":
        DATA_SAP_STATE["selected_mode"]="generated"
        if APPLIED_DESIGNER_RUNTIME is not None:APPLIED_DESIGNER_RUNTIME["data_input"]={"mode":"generated","ready":True}
        return {"status":"selected","mode":"generated"}
    if mode=="real_wms":
        ready=DATA_SAP_STATE.get("ready_wms_data") or {}
        if ready.get("mode")!="real_wms" or not ready.get("ready"):return JSONResponse(status_code=409,content={"error":"Real WMS data is not ready. Upload and reconcile SAP WM data first."})
        DATA_SAP_STATE["selected_mode"]="real_wms"
        if APPLIED_DESIGNER_RUNTIME is not None:
            if ready.get("warehouse_id") and ready.get("warehouse_id")!=APPLIED_DESIGNER_RUNTIME.get("warehouse_id"):
                return JSONResponse(status_code=409,content={"error":"The ready WMS workload belongs to a different Designer warehouse. Reconcile it against the current warehouse first."})
            APPLIED_DESIGNER_RUNTIME["ready_wms_data"]=ready;APPLIED_DESIGNER_RUNTIME["data_input"]=ready
        return {"status":"selected","mode":"real_wms"}
    return JSONResponse(status_code=400,content={"error":"mode must be generated or real_wms"})

@app.post("/api/designer/bin-mapping/parse")
async def parse_bin_mapping(request: Request, filename: str = "mapping.csv"):
    """Parse CSV/XLSX bin mappings without multipart upload dependencies."""
    try:
        import csv, io
        raw = await request.body()
        ext = Path(filename).suffix.lower()
        if ext == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            ws = wb.active
            values = list(ws.iter_rows(values_only=True))
            if not values:
                return {"rows": []}
            headers = [str(v or "").strip() for v in values[0]]
            records = [dict(zip(headers, row)) for row in values[1:] if any(v is not None and str(v).strip() for v in row)]
        elif ext == ".csv":
            text = raw.decode("utf-8-sig")
            records = list(csv.DictReader(io.StringIO(text)))
        else:
            raise ValueError("Use a .csv or .xlsx mapping file")
        def pick(row, *names):
            norm = {str(k).strip().lower().replace("_", " "): v for k, v in row.items()}
            for n in names:
                if n in norm and norm[n] not in (None, ""):
                    return norm[n]
            return ""
        rows=[]
        for row in records:
            rack=pick(row,"rack","rack name")
            bay=pick(row,"bay","column","columns")
            level=pick(row,"level","row","rows")
            bin_name=pick(row,"bin name","sap bin","storage bin","lgpla","bin")
            if not (rack and bay and level and bin_name):
                continue
            rows.append({"rack":str(rack).strip(),"bay":int(float(bay)),"level":int(float(level)),"bin_name":str(bin_name).strip(),"warehouse_number":str(pick(row,"warehouse","warehouse number","lgnum") or "").strip(),"storage_type":str(pick(row,"storage type","lgtyp") or "").strip(),"source_system":str(pick(row,"source system") or "SAP").strip()})
        return {"filename": filename, "rows": rows, "count": len(rows)}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

def _revalidate_wms_source_for_package(package: dict[str, Any], source: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Re-evaluate the preserved reconciled WMS source workload against a newly applied graph.

    The source workload is spatially reconciled but intentionally not pre-filtered by network
    reachability.  This lets Designer repairs be applied and coverage recalculated without
    asking the user to re-import the same workload file.
    """
    tasks=deepcopy(source.get("source_workload") or source.get("workload") or [])
    if not tasks:
        raise ValueError("Preserved WMS workload contains no tasks")
    candidate=deepcopy(package)
    source_meta={k:deepcopy(v) for k,v in source.items() if k not in ("workload","source_workload")}
    source_meta.update({"mode":"real_wms","ready":True,"warehouse_id":package.get("warehouse_id"),"warehouse_name":package.get("warehouse_name")})
    source_meta["workload"]=tasks
    candidate["data_input"]=source_meta
    scenario=compile_runtime_package(candidate)
    executable_ids=set()
    for order in ((scenario.get("demand") or {}).get("real_orders") or []):
        for row in ((order.get("attributes") or {}).get("wm_rows") or []):
            if row.get("task_id"):
                executable_ids.add(str(row.get("task_id")))
    executable=[x for x in tasks if str(x.get("task_id") or "") in executable_ids]
    runtime_start=((scenario.get("designer_runtime") or {}).get("start_location"))
    diagnostic=_wms_network_diagnostic(candidate,tasks,executable_ids,runtime_start)
    data_input=source_meta
    data_input["source_workload"]=tasks
    data_input["source_task_count"]=len(tasks)
    data_input["workload"]=executable
    data_input["task_count"]=len(executable)
    data_input["network_excluded_count"]=len(tasks)-len(executable)
    data_input["network_ready"]=diagnostic.get("network_excluded_tasks",0)==0
    data_input["network_coverage_pct"]=diagnostic.get("coverage_pct",0)
    data_input["network_diagnostic_summary"]={k:diagnostic.get(k) for k in ("schema","created_at","total_workload_tasks","executable_tasks","network_excluded_tasks","coverage_pct","forklift_components","primary_component_id","primary_rack_access_nodes","total_rack_access_nodes")}
    return data_input,diagnostic

@app.post("/api/designer/runtime/apply")
async def apply_designer_runtime(request: Request):
    global APPLIED_DESIGNER_RUNTIME, LATEST_WMS_NETWORK_DIAGNOSTIC, LATEST_WMS_WORKLOAD_SOURCE
    try:
        body = await request.json()
        package = body.get("package") if isinstance(body, dict) else None
        if not isinstance(package, dict):
            raise ValueError("Missing runtime package")
        layout = package.get("layout") or {}
        graph = layout.get("travel_graph") or {}
        if not graph.get("nodes"):
            raise ValueError("Runtime package has no routing nodes")
        if layout.get("parking_positions") or layout.get("parking_zones"):
            graph["parking"] = compile_parking(layout, graph, package.get("supply"))
        else:
            graph.pop("parking", None)

        # Prefer the canonical Data/SAP reconciled workload when selected.  Otherwise, if the
        # user imported a simulation-ready workload previously, preserve and revalidate that
        # same source workload when the same warehouse is re-applied after network repair.
        source=None
        ready=DATA_SAP_STATE.get("ready_wms_data") or {}
        selected=DATA_SAP_STATE.get("selected_mode") or "generated"
        if selected=="real_wms" and ready.get("ready") and (not ready.get("warehouse_id") or ready.get("warehouse_id")==package.get("warehouse_id")):
            source=deepcopy(ready)
            source["source_workload"]=deepcopy(ready.get("source_workload") or ready.get("workload") or [])
        elif isinstance(LATEST_WMS_WORKLOAD_SOURCE,dict) and (not LATEST_WMS_WORKLOAD_SOURCE.get("warehouse_id") or LATEST_WMS_WORKLOAD_SOURCE.get("warehouse_id")==package.get("warehouse_id")):
            source=deepcopy(LATEST_WMS_WORKLOAD_SOURCE)

        if source and (source.get("source_workload") or source.get("workload")):
            if package.get("schema") in {"warehouse-simulation-runtime-v1","warehouse-simulation-runtime-v2","warehouse-simulation-runtime-v3"}:
                data_input,diagnostic=_revalidate_wms_source_for_package(package,source)
                package["ready_wms_data"]=data_input
                package["data_input"]=data_input
                LATEST_WMS_NETWORK_DIAGNOSTIC=diagnostic
                LATEST_WMS_WORKLOAD_SOURCE={k:deepcopy(v) for k,v in data_input.items() if k!="workload"}
            else:
                # Backward-compatible attachment for older/minimal runtime packages.
                # Current Designer v3 packages always take the revalidation path above.
                package["ready_wms_data"]=source
                package["data_input"]=source
        else:
            package["data_input"]={"mode":"generated","ready":True}

        APPLIED_DESIGNER_RUNTIME = package
        di=package.get("data_input") or {}
        return {"status":"applied","warehouse_id":package.get("warehouse_id"),"warehouse_name":package.get("warehouse_name"),"applied_at":package.get("applied_at"),"routing_nodes":len(graph.get("nodes") or []),"directed_edges":len(graph.get("edges") or []),"data_mode":di.get("mode","generated"),"wms_network_ready":di.get("network_ready"),"wms_executable_tasks":di.get("task_count"),"wms_network_excluded":di.get("network_excluded_count")}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


def _wms_network_diagnostic(package: dict[str, Any], tasks: list[dict[str, Any]], executable_task_ids: set[str], start_location: str | None = None) -> dict[str, Any]:
    """Explain why spatially matched WMS tasks are/are not executable on the applied travel graph."""
    layout=package.get("layout") or {}
    graph=layout.get("travel_graph") or {}
    nodes={str(n.get("id")):n for n in (graph.get("nodes") or []) if n.get("id")}
    # Forklift-capable network only. Build both directed and weak adjacency.
    weak={nid:set() for nid in nodes}; directed={nid:set() for nid in nodes}
    for e in graph.get("edges") or []:
        modes=set(e.get("modes") or [])
        if "forklift" not in modes:
            continue
        a,b=str(e.get("from") or ""),str(e.get("to") or "")
        if a not in nodes or b not in nodes:
            continue
        directed[a].add(b); weak[a].add(b); weak[b].add(a)
    # Weak components.
    comp={}; components=[]
    for nid in nodes:
        if nid in comp: continue
        cid=len(components); stack=[nid]; members=[]; comp[nid]=cid
        while stack:
            x=stack.pop(); members.append(x)
            for y in weak.get(x,()):
                if y not in comp: comp[y]=cid; stack.append(y)
        components.append(members)
    rack_nodes=[n for n in nodes.values() if n.get("type")=="rack_access"]
    rack_count={cid:0 for cid in range(len(components))}
    for n in rack_nodes:
        rack_count[comp.get(str(n.get("id")),-1)]=rack_count.get(comp.get(str(n.get("id")),-1),0)+1
    start_location=str(start_location or "")
    if start_location in comp:
        primary=comp[start_location]
    else:
        primary=max(rack_count,key=lambda c:rack_count[c],default=(0 if components else -1))
    # Directed reachability from the runtime start location when available.
    directed_reachable=set()
    if start_location in nodes:
        stack=[start_location]; directed_reachable.add(start_location)
        while stack:
            x=stack.pop()
            for y in directed.get(x,()):
                if y not in directed_reachable: directed_reachable.add(y); stack.append(y)
    else:
        directed_reachable={nid for nid,cid in comp.items() if cid==primary}

    # Resolve WMS bin -> rack/bay -> graph access nodes using *all* applied bins, not only currently reachable ones.
    access_by_rack_bay={}
    for n in rack_nodes:
        key=(str(n.get("rack_id") or ""),int(n.get("bay") or 0))
        access_by_rack_bay.setdefault(key,[]).append(str(n.get("id")))
    bin_map={}
    rack_meta={str(r.get("id") or ""):r for r in (layout.get("racks") or [])}
    for rack in layout.get("racks") or []:
        rid=str(rack.get("id") or "")
        for b in rack.get("bins") or []:
            name=str(b.get("bin_name") or b.get("generated_name") or b.get("location_id") or "").strip().upper()
            if not name: continue
            bay=int(b.get("bay") or 0)
            bin_map.setdefault(name,{"rack_id":rid,"rack_name":rack.get("name"),"bay":bay,"storage_type":str(b.get("storage_type") or ""),"physical_aisle_id":str(b.get("physical_aisle_id") or rack.get("physical_aisle_id") or ""),"wms_aisle":b.get("wms_aisle",rack.get("wms_aisle")),"access_nodes":access_by_rack_bay.get((rid,bay),[])})

    excluded=[]; by_group={}
    for row in tasks:
        tid=str(row.get("task_id") or "")
        if tid in executable_task_ids: continue
        source=str(row.get("source_bin") or row.get("source_spatial_bin") or "").strip().upper()
        info=bin_map.get(source)
        reason="UNKNOWN"
        access=""; cid=None
        if not info:
            reason="BIN_NOT_IN_APPLIED_MODEL"
        elif not info.get("access_nodes"):
            reason="NO_RACK_ACCESS_NODE"
        else:
            # Prefer an access node in the primary component, otherwise first available.
            candidates=info["access_nodes"]
            access=next((x for x in candidates if comp.get(x)==primary),candidates[0])
            cid=comp.get(access)
            if cid!=primary:
                reason="DISCONNECTED_COMPONENT"
            elif access not in directed_reachable:
                reason="DIRECTION_OR_START_REACHABILITY"
            else:
                reason="RUNTIME_ROUTE_FILTERED"
        gkey=(info or {}).get("physical_aisle_id") or (info or {}).get("rack_id") or source or "UNRESOLVED"
        g=by_group.setdefault(gkey,{"group_id":gkey,"physical_aisle_id":(info or {}).get("physical_aisle_id"),"rack_ids":set(),"rack_names":set(),"component_ids":set(),"storage_types":set(),"task_count":0,"unique_bins":set(),"reasons":{},"sample_bins":[]})
        g["task_count"]+=1; g["unique_bins"].add(source)
        if info:
            if info.get("rack_id"): g["rack_ids"].add(info["rack_id"])
            if info.get("rack_name"): g["rack_names"].add(str(info["rack_name"]))
            if info.get("storage_type"): g["storage_types"].add(str(info["storage_type"]))
        if cid is not None: g["component_ids"].add(cid)
        g["reasons"][reason]=g["reasons"].get(reason,0)+1
        if source and source not in g["sample_bins"] and len(g["sample_bins"])<8: g["sample_bins"].append(source)
        excluded.append({"task_id":tid,"source_bin":source,"reason":reason,"access_node_id":access or None,"component_id":cid,"physical_aisle_id":(info or {}).get("physical_aisle_id"),"rack_id":(info or {}).get("rack_id")})

    ftpp=float((layout.get("canvas") or {}).get("feet_per_px") or 1.0)
    primary_nodes=[nodes[nid] for nid in (components[primary] if primary is not None and 0<=primary<len(components) else []) if nid in nodes]
    bridge_cache={}
    def nearest_bridge(cid):
        if cid is None or cid==primary or cid not in range(len(components)) or not primary_nodes: return None
        if cid in bridge_cache:return bridge_cache[cid]
        best=None
        for sid in components[cid]:
            s=nodes.get(sid)
            if not s: continue
            sx,sy=float(s.get("x_ft") or 0),float(s.get("y_ft") or 0)
            for t in primary_nodes:
                dx=sx-float(t.get("x_ft") or 0);dy=sy-float(t.get("y_ft") or 0);d2=dx*dx+dy*dy
                if best is None or d2<best[0]: best=(d2,s,t)
        if best:
            d2,s,t=best
            bridge_cache[cid]={"gap_ft":round(d2**0.5,3),"source_node_id":s.get("id"),"target_node_id":t.get("id"),"source_point_ft":[s.get("x_ft"),s.get("y_ft")],"target_point_ft":[t.get("x_ft"),t.get("y_ft")],"source_point_px":[float(s.get("x_ft") or 0)/ftpp,float(s.get("y_ft") or 0)/ftpp],"target_point_px":[float(t.get("x_ft") or 0)/ftpp,float(t.get("y_ft") or 0)/ftpp]}
        else: bridge_cache[cid]=None
        return bridge_cache[cid]

    groups=[]
    for g in by_group.values():
        cids=sorted(g["component_ids"]); bridge=None
        for cid in cids:
            if cid!=primary:
                bridge=nearest_bridge(cid); break
        groups.append({**{k:v for k,v in g.items() if k not in ("rack_ids","rack_names","component_ids","storage_types","unique_bins")},"rack_ids":sorted(g["rack_ids"]),"rack_names":sorted(g["rack_names"]),"component_ids":cids,"storage_types":sorted(g["storage_types"]),"unique_bin_count":len(g["unique_bins"]),"bridge_suggestion":bridge})
    groups.sort(key=lambda x:(-x["task_count"],str(x.get("group_id"))))
    return {
        "schema":"warehouse-wms-network-diagnostic-v1","build_version":BUILD_VERSION,"build_number":BUILD_NUMBER,
        "created_at":datetime.now().isoformat(),
        "warehouse_id":package.get("warehouse_id"),"warehouse_name":package.get("warehouse_name"),
        "total_workload_tasks":len(tasks),"executable_tasks":len(executable_task_ids),"network_excluded_tasks":len(excluded),
        "coverage_pct":round((len(executable_task_ids)/len(tasks)*100.0) if tasks else 0,2),
        "forklift_components":len(components),"primary_component_id":primary,"primary_rack_access_nodes":rack_count.get(primary,0),"total_rack_access_nodes":len(rack_nodes),
        "affected_groups":groups,"excluded_task_samples":excluded[:200],
    }

@app.get("/api/designer/runtime/wms-network-diagnostics")
def get_wms_network_diagnostics():
    if LATEST_WMS_NETWORK_DIAGNOSTIC is None:
        return JSONResponse(status_code=404,content={"error":"No WMS network diagnostic is available. Import a reconciled WMS workload in Simulation first."})
    return LATEST_WMS_NETWORK_DIAGNOSTIC

@app.get("/api/designer/runtime/wms-workload")
def get_runtime_wms_workload():
    """Return the current imported WMS workload for inspection in Simulation.

    The workload is intentionally exposed read-only.  It preserves SAP/WMS
    identity fields while the DES continues to execute against spatial access
    nodes.
    """
    p=APPLIED_DESIGNER_RUNTIME
    if p is None:
        return JSONResponse(status_code=404,content={"error":"No warehouse is currently applied."})
    di=p.get("data_input") or {}
    if di.get("mode")!="real_wms" or not di.get("ready"):
        return {"mode":"generated","rows":[],"summary":{"imported":0,"executable":0,"excluded":0}}
    source=list(di.get("source_workload") or di.get("workload") or [])
    executable_ids={str(x.get("task_id") or "") for x in (di.get("workload") or [])}

    # Reconstruct the authoritative WMS lifecycle from the active live DES session.
    # WMS rows are grouped by TO/order in discrete-order mode, so every line in the
    # same TO shares the DES task lifecycle while retaining its own SAP identity.
    lifecycle={}
    sid=ACTIVE_LIVE_SESSION_ID
    session=LIVE_SESSIONS.get(sid) if sid else None
    if session and str(session.get("warehouse_id") or "")==str(p.get("warehouse_id") or ""):
        for e in session["runtime"].log:
            typ=str(e.get("event") or "")
            order_ids=[]
            if e.get("order_id") is not None:
                order_ids=[str(e.get("order_id"))]
            elif isinstance(e.get("order_ids"),list):
                order_ids=[str(x) for x in e.get("order_ids") if x is not None]
            for oid in order_ids:
                cur=lifecycle.setdefault(oid,{"status":"WAITING_FOR_RELEASE","resource":"","des_task_id":""})
                if typ in {"ORDER_RELEASED","TASK_CREATED","TASK_RELEASED"}:
                    cur["status"]="RELEASED"
                if typ=="TASK_ASSIGNED":
                    cur["status"]="ASSIGNED"
                    cur["resource"]=str(e.get("worker_id") or cur["resource"] or "")
                    cur["des_task_id"]=str(e.get("task_id") or cur["des_task_id"] or "")
                if typ in {"TRAVEL_BEGIN","EDGE_ENTER","PICK_START","PICK_COMPLETE","DROP_START","DROP_COMPLETE","MATERIAL_ATTACH","MATERIAL_DETACH"}:
                    cur["status"]="IN_PROGRESS"
                    cur["resource"]=str(e.get("worker_id") or cur["resource"] or "")
                    cur["des_task_id"]=str(e.get("task_id") or cur["des_task_id"] or "")
                if typ=="ORDER_COMPLETE":
                    cur["status"]="COMPLETED"
                    cur["des_task_id"]=str(e.get("task_id") or cur["des_task_id"] or "")

    rows=[]
    for i,row in enumerate(source):
        r=deepcopy(row)
        tid=str(r.get("task_id") or "")
        executable=tid in executable_ids
        r["network_status"]="EXECUTABLE" if executable else "NETWORK_EXCLUDED"
        oid=str(r.get("to_number") or r.get("delivery") or "")
        life=lifecycle.get(oid) if executable else None
        r["des_status"]=(life or {}).get("status","WAITING_FOR_RELEASE") if executable else "EXCLUDED"
        r["assigned_resource"]=(life or {}).get("resource","")
        r["des_task_id"]=(life or {}).get("des_task_id","")
        r["row_index"]=i+1
        rows.append(r)
    return {
        "mode":"real_wms",
        "source_file":di.get("source_file"),
        "release_time_basis":di.get("release_time_basis"),
        "rows":rows,
        "summary":{
            "imported":len(source),
            "executable":len(executable_ids),
            "network_excluded":int(di.get("network_excluded_count") or 0),
            "spatial_excluded":int(di.get("excluded_count") or 0),
            "network_ready":bool(di.get("network_ready")),
        },
    }

@app.post("/api/designer/runtime/import-workload")
async def import_simulation_ready_workload(request: Request):
    """Attach a reconciliation-exported WMS workload to the currently applied warehouse."""
    global APPLIED_DESIGNER_RUNTIME, LATEST_WMS_NETWORK_DIAGNOSTIC, LATEST_WMS_WORKLOAD_SOURCE
    if APPLIED_DESIGNER_RUNTIME is None:
        return JSONResponse(status_code=409, content={"error":"Apply a warehouse in Designer before importing a simulation-ready workload."})
    try:
        payload=await request.json()
        if payload.get("schema")!="warehouse-real-workload-v1":
            raise ValueError("Unsupported workload schema. Expected warehouse-real-workload-v1.")
        tasks=list(payload.get("tasks") or [])
        if not tasks:
            raise ValueError("The workload file contains no matched WMS tasks.")
        model=payload.get("spatial_model") or {}
        source_wh=str(model.get("warehouse_id") or "")
        applied_wh=str(APPLIED_DESIGNER_RUNTIME.get("warehouse_id") or "")
        if source_wh and applied_wh and source_wh!=applied_wh:
            raise ValueError(f"Workload Spatial warehouse {source_wh} does not match applied warehouse {applied_wh}.")
        rec=payload.get("reconciliation") or {}
        data_input={
            "mode":"real_wms", "ready":True,
            "schema":"warehouse-real-workload-v1",
            "source_file":payload.get("wms_source_file") or "simulation_ready_wms_workload.json",
            "reconciled_at":payload.get("exported_at") or datetime.now().isoformat(),
            "release_time_basis":rec.get("release_time_basis") or "historical workload",
            "task_count":len(tasks),
            "excluded_count":int(rec.get("excluded_tasks") or 0),
            "resolved_pct":float(rec.get("coverage_pct") or 0),
            "warehouse_id":applied_wh,
            "warehouse_name":APPLIED_DESIGNER_RUNTIME.get("warehouse_name"),
            "workload":tasks,
            "max_release_min":max(float(x.get("release_min") or 0) for x in tasks),
        }
        candidate=deepcopy(APPLIED_DESIGNER_RUNTIME)
        candidate["data_input"]=data_input
        scenario=compile_runtime_package(candidate)
        real_orders=((scenario.get("demand") or {}).get("real_orders") or [])
        executable_ids=set()
        for order in real_orders:
            for row in ((order.get("attributes") or {}).get("wm_rows") or []):
                if row.get("task_id"): executable_ids.add(str(row.get("task_id")))
        executable=[x for x in tasks if str(x.get("task_id") or "") in executable_ids]
        network_excluded=len(tasks)-len(executable)
        runtime_start=((scenario.get("designer_runtime") or {}).get("start_location"))
        diagnostic=_wms_network_diagnostic(candidate,tasks,executable_ids,runtime_start)
        LATEST_WMS_NETWORK_DIAGNOSTIC=diagnostic
        data_input["source_workload"]=deepcopy(tasks)
        data_input["source_task_count"]=len(tasks)
        data_input["workload"]=executable
        data_input["task_count"]=len(executable)
        data_input["network_excluded_count"]=network_excluded
        data_input["network_ready"]=network_excluded==0
        data_input["network_coverage_pct"]=diagnostic.get("coverage_pct",0)
        data_input["network_diagnostic_summary"]={k:diagnostic.get(k) for k in ("schema","created_at","total_workload_tasks","executable_tasks","network_excluded_tasks","coverage_pct","forklift_components","primary_component_id","primary_rack_access_nodes","total_rack_access_nodes")}
        LATEST_WMS_WORKLOAD_SOURCE={k:deepcopy(v) for k,v in data_input.items() if k!="workload"}
        APPLIED_DESIGNER_RUNTIME["data_input"]=data_input
        APPLIED_DESIGNER_RUNTIME["ready_wms_data"]=data_input
        return {"status":"imported","imported_tasks":len(executable),"unreachable_tasks":network_excluded,"reconciliation_excluded":data_input["excluded_count"],"network_diagnostic":diagnostic,"data_input":{k:v for k,v in data_input.items() if k!="workload"}}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/designer/runtime/use-generated")
async def use_generated_runtime_workload(request: Request):
    global APPLIED_DESIGNER_RUNTIME
    if APPLIED_DESIGNER_RUNTIME is None:
        return JSONResponse(status_code=409, content={"error":"No warehouse has been applied to simulation"})
    APPLIED_DESIGNER_RUNTIME["data_input"]={"mode":"generated","ready":True}
    return {"status":"selected","mode":"generated"}

@app.get("/api/designer/runtime/applied")
def get_applied_designer_runtime():
    if APPLIED_DESIGNER_RUNTIME is None:
        return JSONResponse(status_code=404, content={"error":"No warehouse has been applied to simulation"})
    return APPLIED_DESIGNER_RUNTIME


@app.post("/api/designer/physical-profile/validate")
def validate_physical_profile(profile_id: str, supply: dict):
    profile = compile_profiles(supply).get(profile_id)
    if profile is None:
        return JSONResponse(status_code=422, content={"error": "Enter a profile ID."})
    return profile


@app.post("/api/designer/following/preview")
def preview_following(req: DesignerRuntimeRequest):
    package = req.package
    try:
        graph_runtime = ConcurrentWarehouseRuntime(compile_runtime_package(package))
        preview = following_report(package, graph_runtime, None)
        session = LIVE_SESSIONS.get(ACTIVE_LIVE_SESSION_ID) or {}
        live = session.get("following_identity") or {}
        if (preview["identity"]["configuration_id"] == live.get("configuration_id") and
                preview["identity"]["project_id"] and preview["identity"]["project_id"] == live.get("project_id") and
                preview["identity"]["warehouse_id"] == live.get("warehouse_id")):
            preview["live"] = (session.get("last_snapshot") or {}).get("following")
        return preview
    except (KeyError, TypeError, ValueError) as exc:
        return JSONResponse(status_code=422, content={"error": str(exc)})


def following_report(package, runtime, timestamp):
    layout = package.get("layout") or {}
    identity = {"project_id": package.get("project_id"), "project_revision": package.get("project_revision"),
                "warehouse_id": package.get("warehouse_id"),
                "configuration_id": following_configuration_id(layout, package.get("supply") or {})}
    return {"identity": identity, "time_min": timestamp,
            "paths": [{"id": p["id"], "name": p.get("name") or p["id"], "policy": p["occupancy"]}
                      for p in layout.get("paths", []) if (p.get("occupancy") or {}).get("mode") == "SAME_DIRECTION_FOLLOWING"],
            "following": runtime.following_report()}


@app.get("/api/designer/runtime/traffic-policy")
def get_applied_traffic_policy(identity_only: bool = False):
    """Confirm the policy the DES compiler derives from the accepted package."""
    package = APPLIED_DESIGNER_RUNTIME
    if package is None:
        return JSONResponse(status_code=404, content={"error": "No applied warehouse"})
    if identity_only:
        return {"warehouse_id":package.get("warehouse_id"),"project_id":package.get("project_id"),
                "configuration_id":control_configuration_id(package.get("layout") or {}),
                "following_configuration_id":following_configuration_id(package.get("layout") or {}, package.get("supply") or {}),
                "project_revision":package.get("project_revision")}
    try:
        traffic = compile_runtime_package(package)["traffic"]
    except Exception:
        return JSONResponse(status_code=422, content={"error": "Applied policy compilation failed"})
    session = LIVE_SESSIONS.get(ACTIVE_LIVE_SESSION_ID) or {}
    identity = traffic["control_point_identity"]
    session_identity = (session.get("scenario") or {}).get("traffic", {}).get("control_point_identity")
    manager = session["runtime"].traffic if session_identity == identity else None
    runtime_points = manager.control_point_snapshot() if manager else None
    return {
        "warehouse_id": package.get("warehouse_id"),
        "applied_at": package.get("applied_at"),
        "policies": {
            key: traffic["policies"].get(key)
            for key in ("minimum_separation_m", "junction_stop_seconds", "approach_speed_mph", "right_of_way")
        },
        "control_point_count": len(traffic["control_points"]),
        "control_points": traffic["control_points"],
        "control_point_diagnostics": traffic["control_point_diagnostics"],
        "control_point_counts": {**traffic["control_point_counts"], "applied":len(traffic["control_points"]),
                                 "runtime_initialized":len(runtime_points) if runtime_points is not None else None,
                                 "encountered":sum(point["activation_count"]>0 for point in runtime_points) if runtime_points is not None else None},
        "control_point_identity": identity,
    }

@app.get("/api/designer/runtime/project")
def get_applied_designer_project():
    """Rehydrate the exact applied runtime snapshot as a native Designer project.

    Simulation diagnostics must be repaired against the same warehouse model that
    produced the runtime graph, not a browser draft or default Designer state.
    """
    if APPLIED_DESIGNER_RUNTIME is None:
        return JSONResponse(status_code=404, content={"error":"No warehouse has been applied to simulation"})
    p=deepcopy(APPLIED_DESIGNER_RUNTIME)
    wid=str(p.get("warehouse_id") or "warehouse")
    wname=str(p.get("warehouse_name") or "Warehouse")
    warehouse={
        "id":wid,
        "name":wname,
        "layout":deepcopy(p.get("layout") or {}),
        "process_config":deepcopy(p.get("process_config") or {}),
        "demand":deepcopy(p.get("demand") or {}),
        "supply":deepcopy(p.get("supply") or {}),
        "scenarios":deepcopy(p.get("scenarios") or []),
        "active_scenario_id":p.get("active_scenario_id"),
        "last_applied_at":p.get("applied_at"),
    }
    project={
        "schema":"warehouse-simulation-project-v1",
        "name":wname,
        "active_warehouse_id":wid,
        "warehouses":[warehouse],
        "restored_from_applied_runtime":True,
        "restored_at":datetime.now().isoformat(),
    }
    return project

@app.post("/api/designer/live/start")
def designer_live_start(req: DesignerRuntimeRequest):
    """Start an interactive live DES session from the applied designer package."""
    global ACTIVE_LIVE_SESSION_ID
    try:
        scenario=compile_runtime_package(req.package)
        runtime=ConcurrentWarehouseRuntime(scenario)
        orders=generate_orders(scenario)
        runtime.prepare(orders)
        runtime.advance_to(0.0, max_events=50000)
        sid=uuid.uuid4().hex
        snap=runtime.live_snapshot(0.0)
        snap["recent_events"]=runtime.log[-40:]
        # Streaming replay cursor: the browser receives immutable DES events once,
        # then renders continuously between their authoritative timestamps.
        LIVE_SESSIONS[sid]={"runtime":runtime,"visual_time":0.0,"scenario":scenario,"last_snapshot":snap,"stream_cursor":len(runtime.log),"warehouse_id":req.package.get("warehouse_id"),"data_mode":((req.package.get("data_input") or {}).get("mode") or "generated"),"run_label":req.package.get("run_label"),"operational_source":((req.package.get("supply") or {}).get("operational_source") or "Warehouse operations time study")}
        active_following = following_report(req.package, runtime, 0)
        LIVE_SESSIONS[sid]["following_identity"] = active_following["identity"]
        ACTIVE_LIVE_SESSION_ID=sid
        return {"session_id":sid,"snapshot":snap,"scenario":scenario,"events":runtime.log[:],
                "event_cursor":len(runtime.log),"following":active_following}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/designer/replay/start")
def designer_replay_start(req: DesignerRuntimeRequest):
    """Run the Python DES once and return its authoritative event timeline for smooth client replay.

    This follows the proven V25.2 playback pattern: Python owns DES decisions and event
    timestamps; the browser owns only the visual clock between those immutable events.
    """
    try:
        scenario = compile_runtime_package(req.package)
        runtime = ConcurrentWarehouseRuntime(scenario)
        orders = generate_orders(scenario)
        summary = runtime.run(orders)
        workers = sorted({e.get("worker_id") for e in runtime.log if e.get("worker_id")})
        return {
            "scenario": scenario,
            "summary": summary,
            "workers": workers,
            "events": runtime.log,
        }
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

@app.post("/api/designer/runtime/run")
def run_designer_runtime(req: DesignerRuntimeRequest):
    try:
        scenario=compile_runtime_package(req.package)
        runtime=ConcurrentWarehouseRuntime(scenario)
        orders=generate_orders(scenario)
        summary=runtime.run(orders)
        return {"scenario":scenario,"summary":summary,"events":runtime.log[:1000]}
    except Exception as exc:
        return JSONResponse(status_code=400,content={"error":str(exc)})

@app.get("/network-simulation", response_class=HTMLResponse)
def network_simulation_page():
    return (ROOT / "studio" / "static" / "network_simulation.html").read_text(encoding="utf-8")

@app.post("/api/runtime/run")
def run_concurrent_runtime(req: RuntimeRequest):
    try:
        scenario=_runtime_scenario(req.scenario)
        runtime = ConcurrentWarehouseRuntime(scenario)
        orders = generate_orders(scenario)
        summary = runtime.run(orders)
        summary["event_preview"] = runtime.log[:120]
        return summary
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

@app.post("/api/live/start")
def live_start(req: RuntimeRequest):
    global ACTIVE_LIVE_SESSION_ID
    try:
        scenario=_runtime_scenario(req.scenario)
        runtime=ConcurrentWarehouseRuntime(scenario)
        orders=generate_orders(scenario)
        runtime.prepare(orders)
        # Execute all zero-time initialization so workers/tasks/routes are visible immediately.
        runtime.advance_to(0.0, max_events=50000)
        sid=uuid.uuid4().hex
        snap=runtime.live_snapshot(0.0)
        LIVE_SESSIONS[sid]={"runtime":runtime,"visual_time":0.0,"scenario":scenario,"last_snapshot":snap,"stream_cursor":len(runtime.log),"warehouse_id":None,"data_mode":str(((scenario.get("demand") or {}).get("source") or "generated"))}
        ACTIVE_LIVE_SESSION_ID=sid
        return {"session_id":sid,"snapshot":snap,"events":list(runtime.log),"event_cursor":len(runtime.log)}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/live/advance")
def live_advance(req: LiveAdvanceRequest):
    session=LIVE_SESSIONS.get(req.session_id)
    if not session:
        return JSONResponse(status_code=404, content={"error":"Live simulation session not found"})
    try:
        rt=session["runtime"]
        current=float(session["visual_time"])
        requested=current+float(req.delta_minutes) if req.target_min is None else req.target_min
        target=max(current,min(requested,current+240.0))
        cursor=req.after_event_cursor if req.after_event_cursor is not None else int(session.get("stream_cursor", len(rt.log)))
        if not 0 <= cursor <= len(rt.log):
            return JSONResponse(status_code=409,content={"error":"Playback event cursor is outside the live session"})
        rt.advance_to(target,max_events=max(1,min(int(req.max_events),200000)))
        next_event=rt.env.peek()
        if next_event is not None and next_event <= target:
            # The event budget was exhausted before authorizing the requested time.
            target=max(current,rt.env.now)
        session["visual_time"]=target
        if req.horizon_min is not None:
            session["run_horizon_min"]=max(0.0,float(req.horizon_min))
        snap=rt.live_snapshot(target)
        snap["recent_events"]=rt.log[-40:]
        session["last_snapshot"]=snap
        new_events=rt.log[cursor:]
        session["stream_cursor"]=len(rt.log)
        horizon=float(session.get("run_horizon_min") or 0.0)
        horizon_reached=bool(horizon>0 and target>=horizon-1e-9)
        run_finished=bool(snap["complete"] or horizon_reached)
        if run_finished:
            snap["summary"]=rt.summary()
            global LATEST_RUN_ANALYTICS
            session["analytics_finalized"]=True
            session["analysis_end_min"]=horizon if horizon_reached else float(target)
            session["completion_reason"]="DES_COMPLETE" if snap["complete"] else "HORIZON_COMPLETE"
            # Persist exactly once per live session. The browser may poll the
            # horizon more than once while rendering its final frame.
            if not session.get("analytics_persisted"):
                LATEST_RUN_ANALYTICS=_runtime_run_analytics(req.session_id,session)
                _persist_run_analytics(LATEST_RUN_ANALYTICS)
                session["analytics_persisted"]=True
            else:
                LATEST_RUN_ANALYTICS=_runtime_run_analytics(req.session_id,session)
        return {"session_id":req.session_id,"snapshot":snap,"events":new_events,"event_cursor":len(rt.log),"buffered_until_min":target,
                "run_saved":bool(session.get("analytics_persisted")),"completion_reason":session.get("completion_reason")}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/live/step")
def live_step(req: LiveSessionRequest):
    session=LIVE_SESSIONS.get(req.session_id)
    if not session:
        return JSONResponse(status_code=404, content={"error":"Live simulation session not found"})
    try:
        rt=session["runtime"]
        next_time=rt.env.peek()
        if next_time is not None:
            rt.step_event()
            session["visual_time"]=max(float(session["visual_time"]),float(rt.env.now))
        snap=rt.live_snapshot(session["visual_time"])
        snap["recent_events"]=rt.log[-40:]
        session["last_snapshot"]=snap
        if snap["complete"]: snap["summary"]=rt.summary()
        return {"session_id":req.session_id,"snapshot":snap}
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error":str(exc)})

@app.post("/api/live/stop")
def live_stop(req: LiveSessionRequest):
    global ACTIVE_LIVE_SESSION_ID
    LIVE_SESSIONS.pop(req.session_id,None)
    if ACTIVE_LIVE_SESSION_ID == req.session_id:
        ACTIVE_LIVE_SESSION_ID = None
    return {"stopped":True}

@app.get("/api/live/latest")
def live_latest():
    """Return the most recently started live session without advancing DES time.

    This is the read-only bridge used by external renderers such as NVIDIA
    Omniverse. Studio remains the simulation controller.
    """
    sid=ACTIVE_LIVE_SESSION_ID
    session=LIVE_SESSIONS.get(sid) if sid else None
    if not session:
        return JSONResponse(status_code=404, content={"error":"No active live simulation session"})
    snap=session.get("last_snapshot") or session["runtime"].live_snapshot(session.get("visual_time",0.0))
    return {"session_id":sid,"snapshot":snap,"following_identity":session.get("following_identity")}

@app.get("/api/omniverse/state")
def omniverse_state():
    """Compact renderer-oriented state for Omniverse polling."""
    sid=ACTIVE_LIVE_SESSION_ID
    session=LIVE_SESSIONS.get(sid) if sid else None
    if not session:
        return JSONResponse(status_code=404, content={"error":"No active live simulation session"})
    snap=session.get("last_snapshot") or session["runtime"].live_snapshot(session.get("visual_time",0.0))
    workers=[]
    for w in snap.get("workers",[]):
        pos=w.get("position") or {}
        workers.append({
            "id":w.get("worker_id"),
            "status":w.get("status"),
            "task_id":w.get("task_id"),
            "location":w.get("location"),
            "destination":w.get("destination"),
            "x":pos.get("x"),
            "y":pos.get("y"),
            "route":w.get("route") or [],
            "tour_route":w.get("tour_route") or [],
        })
    return {
        "session_id":sid,
        "time_min":snap.get("time_min"),
        "des_time_min":snap.get("des_time_min"),
        "complete":snap.get("complete",False),
        "fidelity":(snap.get("warehouse_layout") or {}).get("fidelity"),
        "workers":workers,
        "kpis":{
            "orders_completed":snap.get("orders_completed",0),
            "tasks_completed":snap.get("tasks_completed",0),
            "task_queue":snap.get("task_queue",0),
            "traffic_conflicts":snap.get("traffic_conflicts",0),
            "traffic_blocked_minutes":snap.get("traffic_blocked_minutes",0),
            "total_operating_cost":snap.get("total_operating_cost",0),
        },
    }


@app.get("/lane-showcase")
def lane_showcase():
    return FileResponse(Path(__file__).parent / "static" / "lane_showcase.html")


@app.get("/pa2-operational")
def pa2_operational():
    return FileResponse(Path(__file__).parent / "static" / "pa2_operational.html")

# ---------------------------------------------------------------------------
# v0.22.1 Python-DES browser visualization (synthetic workload only)
# Python runs the authoritative DES; the browser only replays/interpolates events.
# ---------------------------------------------------------------------------
from warehouse_sim.routing.pa2_schematic import PA2SchematicRouter
from warehouse_sim.adapters.synthetic import demo_resources, demo_tasks, demo_router, LOCATIONS as V022_LOCATIONS
from warehouse_sim.runtime.simulation import PythonWarehouseSimulation

@app.get("/api/v022/synthetic-run")
def v022_synthetic_run(resources: int = 3, dispatch: str = "fifo"):
    sim=PythonWarehouseSimulation(demo_resources(resources), demo_router(), dispatch=dispatch)
    summary=sim.run(demo_tasks())
    return {
        "engine":"PYTHON_DES_CORE",
        "authority":"python",
        "data":"synthetic",
        "summary":summary,
        "locations":{k:{"x":v[0],"y":v[1]} for k,v in V022_LOCATIONS.items()},
        "resources":[{"id":r.id,"equipment_id":r.equipment_id,"efficiency":r.efficiency} for r in sim.resources],
        "events":sim.events.rows(),
    }

@app.get("/python-des", response_class=HTMLResponse)
def python_des_visualization():
    return FileResponse(Path(__file__).parent / "static" / "python_des.html")

# v0.23 Unified Studio: mature PA2 UI + authoritative Python DES (synthetic demand)
from pydantic import BaseModel
from typing import Any
from warehouse_sim.domain.models import PickTask, PickingResource
class V023RunRequest(BaseModel):
    horizon_min: float=30.0
    initial_backlog:int=8
    rate_per_hour:float=86.0
    demand_mode:str='waveless'
    demand_pattern:str='fixed'
    wave_size:int=40
    wave_every_min:float=30.0
    wave_delay_min:float=0.0
    resources:list[dict[str,Any]]=[]
    seed:int=42
    zone_mix:dict[str,float]={"E":20,"W":40,"P":25,"R":15}
    manual_tasks:list[dict[str,Any]]=[]

V023_AISLES={"E":list(range(0,9)),"W":list(range(1,14)),"P":list(range(1,10)),"R":list(range(1,9))}

def _v023_location(rng, zone_mix):
    zones=[z for z in ("E","W","P","R") if float(zone_mix.get(z,0))>0]
    if not zones: zones=["E","W","P","R"]
    weights=[max(0.0,float(zone_mix.get(z,0))) for z in zones]
    z=rng.choices(zones,weights=weights,k=1)[0] if sum(weights)>0 else rng.choice(zones)
    a=rng.choice(V023_AISLES[z]); col=rng.randint(1,98); level=rng.randint(1,6)
    return f"{z}{a:02d}{col:02d}{level:02d}",f"{z}{a:02d}"

def _v023_tasks(q):
    import random, math
    rng=random.Random(q.seed); times=[0.0]*max(0,q.initial_backlog)
    if q.demand_mode=='wave':
        t=max(0.0,q.wave_delay_min)
        while t<=q.horizon_min:
            times += [t]*max(1,q.wave_size); t+=max(.1,q.wave_every_min)
    elif q.rate_per_hour>0:
        mean=60/q.rate_per_hour; t=mean
        while t<=q.horizon_min:
            times.append(t)
            if q.demand_pattern=='random': t += -math.log(max(1e-12,1-rng.random()))*mean
            else: t += mean
    out=[]
    for i,t in enumerate(sorted(times)[:2000],1):
        loc,aisle=_v023_location(rng,q.zone_mix)
        out.append(PickTask(f'TO-{i:04d}',f'D-{i:04d}',loc,aisle,material=f'MAT-{i%80+1:03d}',release_time=t))
    base=len(out)
    for j,m in enumerate(q.manual_tasks,1):
        z=str(m.get('zone','W')).upper(); a=int(m.get('aisle',1)); col=int(m.get('column',1)); lev=int(m.get('level',1))
        if z not in V023_AISLES or a not in V023_AISLES[z]: continue
        col=max(1,min(98,col)); lev=max(1,min(99,lev)); loc=f"{z}{a:02d}{col:02d}{lev:02d}"
        rel=max(0.0,float(m.get('release_time',0)))
        qty=max(1,int(m.get('quantity',1)))
        for k in range(qty):
            n=base+len([x for x in out if x.id.startswith('MAN-')])+1
            out.append(PickTask(f'MAN-{j:03d}-{k+1:02d}',f'MD-{j:03d}',loc,f'{z}{a:02d}',material=str(m.get('material') or f'MANUAL-{j:03d}'),release_time=rel))
    return sorted(out,key=lambda t:(t.release_time,t.id))

@app.post('/api/v023/run')
def v023_run(q:V023RunRequest):
    raw=q.resources or [{'id':f'P{i:02d}','equipment_id':f'FL{i:02d}','efficiency':1.0} for i in range(1,11)]; rs=[]
    for i,x in enumerate(raw[:10],1):
        if x.get('enabled',True) is False: continue
        r=PickingResource(str(x.get('id',f'P{i:02d}')),str(x.get('equipment_id',f'FL{i:02d}')),efficiency=float(x.get('efficiency',1)))
        r.base_speed_ft_s=float(x.get('baseSpeed',4)); r.base_pick_seconds=float(x.get('basePick',12)); r.confirm_seconds=float(x.get('confirm',4)); r.align_seconds=float(x.get('alignBase',4)); r.level_seconds=float(x.get('levelSeconds',2.5)); r.drop_seconds=float(x.get('dropBase',18)); rs.append(r)
    if not rs: rs=[PickingResource('P01','FL01')]
    router=PA2SchematicRouter(); tasks=_v023_tasks(q)
    for t in tasks:
        router.validate_route('PICKERS',t.location); router.validate_route(t.location,'PACK')
    sim=PythonWarehouseSimulation(rs,router); summary=sim.run(tasks)
    return {'engine':'PYTHON_DES_CORE','authority':'python','data':'synthetic','summary':summary,'events':sim.events.rows(),'resources':[{'id':r.id,'equipment_id':r.equipment_id} for r in rs],
            'task_catalog':[{'task_id':t.id,'delivery_id':t.delivery_id,'location':t.location,'aisle':t.aisle,'release_time':t.release_time,'material':t.material} for t in tasks]}
@app.get('/unified-studio')
def unified_studio(): return FileResponse(Path(__file__).parent/'static'/'unified_studio.html')

# ---------------------------------------------------------------------------
# v0.24.0 Unified Python-DES Experiment Runner
# Uses the exact same PythonWarehouseSimulation, PA2 router, demand generator,
# resource physics, aisle locks and service-time model as /api/v023/run.
# ---------------------------------------------------------------------------
class V024ExperimentRun(BaseModel):
    name: str
    demand: dict[str,Any]
    resources: list[dict[str,Any]]=[]

class V024ExperimentRequest(BaseModel):
    horizon_min: float=480.0
    seed: int=42
    zone_mix: dict[str,float]={"E":20,"W":40,"P":25,"R":15}
    runs: list[V024ExperimentRun]=[]

def _v024_resources(raw):
    raw=raw or [{'id':f'P{i:02d}','equipment_id':f'FL{i:02d}','efficiency':1.0} for i in range(1,11)]
    rs=[]
    for i,x in enumerate(raw[:10],1):
        if x.get('enabled',True) is False: continue
        r=PickingResource(str(x.get('id',f'P{i:02d}')),str(x.get('equipment_id',f'FL{i:02d}')),efficiency=float(x.get('efficiency',1)))
        r.base_speed_ft_s=float(x.get('baseSpeed',4)); r.base_pick_seconds=float(x.get('basePick',12)); r.confirm_seconds=float(x.get('confirm',4)); r.align_seconds=float(x.get('alignBase',4)); r.level_seconds=float(x.get('levelSeconds',2.5)); r.drop_seconds=float(x.get('dropBase',18)); rs.append(r)
    return rs or [PickingResource('P01','FL01')]

def _v024_one_experiment(run, horizon_min, seed, zone_mix):
    d=run.demand or {}
    q=V023RunRequest(
        horizon_min=float(horizon_min), initial_backlog=int(d.get('initialBacklog',8)),
        rate_per_hour=float(d.get('ratePerHour',86)), demand_mode=str(d.get('mode','waveless')),
        demand_pattern=str(d.get('pattern','fixed')), wave_size=int(d.get('waveSize',40)),
        wave_every_min=float(d.get('waveEveryMin',30)), wave_delay_min=float(d.get('waveDelayMin',0)),
        seed=int(seed), zone_mix=zone_mix, resources=run.resources
    )
    rs=_v024_resources(run.resources); router=PA2SchematicRouter(); tasks=_v023_tasks(q)
    for t in tasks: router.validate_route('PICKERS',t.location); router.validate_route(t.location,'PACK')
    sim=PythonWarehouseSimulation(rs,router); sim.run_until(tasks,float(horizon_min))
    events=sim.events.rows(); completed=[t for t in sim.tasks.values() if t.completed_at is not None]
    arrived=len(sim.tasks); end_backlog=max(0,arrived-len(completed)); hours=max(float(horizon_min)/60.0,1e-9)
    waits=[float(e.get('details',{}).get('wait_min',0) or 0) for e in events if e.get('event_type')=='AISLE_ENTER']
    cycles=[t.completed_at-t.release_time for t in completed]
    util=[100.0*min(float(horizon_min),r.busy_minutes)/max(float(horizon_min),1e-9) for r in rs]
    max_wait=max(waits,default=0.0)
    by_aisle={}
    for e in events:
        if e.get('event_type')=='AISLE_ENTER':
            a=e.get('location') or 'UNKNOWN'; by_aisle.setdefault(a,[]).append(float(e.get('details',{}).get('wait_min',0) or 0))
    top=sorted(({'aisle':a,'avg_wait_min':sum(v)/len(v),'max_wait_min':max(v),'entries':len(v)} for a,v in by_aisle.items()),key=lambda x:(x['avg_wait_min'],x['max_wait_min']),reverse=True)[:5]
    return {
        'name':run.name,'engine':'PYTHON_DES_CORE','authority':'python','horizon_min':float(horizon_min),
        'resources':len(rs),'arrived':arrived,'completed':len(completed),'throughput_per_hour':len(completed)/hours,
        'end_backlog':end_backlog,'avg_cycle_min':sum(cycles)/len(cycles) if cycles else 0.0,
        'avg_util_pct':sum(util)/len(util) if util else 0.0,'avg_aisle_wait_min':sum(waits)/len(waits) if waits else 0.0,
        'max_aisle_wait_min':max_wait,'total_distance_ft':sum(r.distance_ft for r in rs),'event_count':len(events),
        'top_aisles':top
    }

@app.post('/api/v024/experiments')
def v024_experiments(q:V024ExperimentRequest):
    try:
        rows=[_v024_one_experiment(r,q.horizon_min,q.seed,q.zone_mix) for r in q.runs[:20]]
        return {'engine':'PYTHON_DES_CORE','authority':'python','mode':'headless_fixed_horizon','runs':rows}
    except Exception as exc:
        return JSONResponse(status_code=400,content={'error':str(exc)})

# ---------------------------------------------------------------------------
# v0.25.0 Headless Experiment Studio
# Batch/replication API on the SAME authoritative Python DES engine.
# ---------------------------------------------------------------------------
class V025ExperimentRun(BaseModel):
    name: str
    demand: dict[str,Any]
    resources: list[dict[str,Any]]=[]

class V025BatchRequest(BaseModel):
    horizon_min: float=480.0
    base_seed: int=42
    replications: int=3
    zone_mix: dict[str,float]={"E":20,"W":40,"P":25,"R":15}
    runs: list[V025ExperimentRun]=[]

@app.post('/api/v025/experiments')
def v025_experiments(q:V025BatchRequest):
    import statistics
    reps=max(1,min(20,int(q.replications)))
    if not q.runs: return {'engine':'PYTHON_DES_CORE','authority':'python','mode':'headless_replications','runs':[]}
    if len(q.runs)>30: return JSONResponse(status_code=400,content={'error':'Maximum 30 scenarios per batch'})
    out=[]
    metrics=['arrived','completed','throughput_per_hour','end_backlog','avg_cycle_min','avg_util_pct','avg_aisle_wait_min','max_aisle_wait_min','total_distance_ft']
    for ri,raw in enumerate(q.runs):
        run=V024ExperimentRun(name=raw.name,demand=raw.demand,resources=raw.resources)
        rows=[]
        for k in range(reps):
            seed=int(q.base_seed)+k
            row=_v024_one_experiment(run,q.horizon_min,seed,q.zone_mix)
            row['seed']=seed; rows.append(row)
        agg={}
        for m in metrics:
            vals=[float(r[m]) for r in rows]
            agg[m]=sum(vals)/len(vals)
            agg[m+'_min']=min(vals); agg[m+'_max']=max(vals)
            agg[m+'_stdev']=statistics.stdev(vals) if len(vals)>1 else 0.0
        out.append({'name':raw.name,'resources':rows[0]['resources'],'replications':reps,'aggregate':agg,'replication_rows':rows})
    return {'engine':'PYTHON_DES_CORE','authority':'python','mode':'headless_replications','horizon_min':q.horizon_min,'base_seed':q.base_seed,'replications':reps,'runs':out}

@app.get('/experiment-studio')
def experiment_studio(): return FileResponse(Path(__file__).parent/'static'/'experiment_studio.html')

# v0.25.2 Travel Network Designer — reusable spatial/network authoring layer
@app.get('/travel-path-designer')
def travel_path_designer():
    return FileResponse(Path(__file__).parent / 'static' / 'travel_path_designer.html')


@app.get("/following-report.js")
def following_report_script():
    return FileResponse(Path(__file__).parent / "static" / "following_report.js", media_type="text/javascript")


@app.get("/designer-occupancy.js")
def designer_occupancy_script():
    return FileResponse(Path(__file__).parent / "static" / "designer_occupancy.js", media_type="text/javascript")


@app.get("/designer-parking.js")
def designer_parking_script():
    return FileResponse(Path(__file__).parent / "static" / "designer_parking.js", media_type="text/javascript")


@app.post("/api/designer/parking/compile")
def preview_designer_parking(payload: dict[str, Any]):
    layout, graph, supply = (payload.get(key) or {} for key in ("layout", "graph", "supply"))
    report = compile_parking(layout, graph, supply)
    if not report["compiled"]:
        return report
    physical = designer_graph_to_physical(graph)
    profiles = compile_profiles(supply)
    compile_occupancy(layout, graph, physical["edges"], profiles)
    add_parking_topology(physical, report)
    runtime = ConcurrentWarehouseRuntime({"parking": report, "physical_network": physical,
        "traffic": {"physical_profiles": profiles, "profile_by_mode": supply.get("profile_by_mode") or {},
                    "policies": layout.get("traffic_policies") or {}}})
    report["execution_validation"] = runtime.parking.validation
    report["summary"]["executable_capacity"] = {mode: sum(
        not row["errors"] and row["mode_errors"].get(mode) == [] for row in runtime.parking.validation.values())
        for mode in report["summary"]["capacity"]}
    for zone in report["zones"]:
        validation = [runtime.parking.validation[bay] for bay in zone["position_ids"]
                      if bay in runtime.parking.validation]
        zone["executable_capacity"] = sum(not row["errors"] and any(not errors for errors in row["mode_errors"].values())
                                          for row in validation)
        zone["execution_errors"] = sorted({error for row in validation
            for error in [*row["errors"], *(e for errors in row["mode_errors"].values() for e in errors)]})
    return report

# --- Unified PADC capability layer -------------------------------------------------
PADC_HUB = ROOT / "studio" / "static" / "padc_hub.html"

@app.get("/padc", response_class=HTMLResponse)
def padc_hub():
    return PADC_HUB.read_text(encoding="utf-8")

@app.get("/api/workspace/status")
def workspace_status(root: str = ""):
    if not root:
        return {"root": "", "ready_count": 0, "layers": [], "message": "Enter a warehouse workspace path."}
    workspace = Path(root)
    if not workspace.is_absolute():
        workspace = ROOT / workspace
    checks = [
        ("SAP WM raw/staged data", workspace / "raw" / "LTAP.csv"),
        ("Historical replay", workspace / "results" / "baseline_graph.json"),
        ("Warehouse physical graph", workspace / "graph" / "pa2_physical.json"),
        ("Canonical inventory", workspace / "production" / "canonical" / "inventory" / "inventory_segment.parquet"),
        ("Constraint-aware slotting", workspace / "production" / "results" / "unified_slotting_v2" / "unified_slotting_ranking.parquet"),
        ("Congestion analytics", workspace / "results" / "congestion"),
    ]
    layers = [{"name": n, "ready": p.exists(), "path": str(p)} for n, p in checks]
    return {"root": str(workspace), "ready_count": sum(1 for x in layers if x["ready"]), "layers": layers}

@app.get("/api/padc/status")
def padc_status_legacy(root: str = ""):
    return workspace_status(root)
