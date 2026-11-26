"""Warehouse Simulation Studio -> NVIDIA Omniverse live bridge.

Run this file INSIDE an Omniverse/Kit Script Editor after opening
exports/PA2_Warehouse.usda. Studio remains the simulation controller; this
bridge polls its read-only /api/omniverse/state endpoint and updates picker
prims/routes in the currently open USD stage.
"""
from __future__ import annotations

import asyncio
import json
import urllib.request

import omni.usd
from pxr import Gf, Sdf, UsdGeom

STUDIO_URL = "http://127.0.0.1:8000"
POLL_SECONDS = 0.10
ACTOR_Z = 4.0
ROUTE_Z = 0.6

_STATUS_COLOR = {
    "IDLE": (0.45, 0.45, 0.45),
    "ASSIGNED": (0.95, 0.65, 0.10),
    "TRAVELING": (0.10, 0.55, 0.95),
    "PICKING": (0.20, 0.75, 0.30),
}


def _safe_name(value: str) -> str:
    out = "".join(c if c.isalnum() or c == "_" else "_" for c in str(value))
    return out or "Actor"


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=2.0) as response:
        return json.loads(response.read().decode("utf-8"))


class WarehouseLiveBridge:
    def __init__(self, studio_url=STUDIO_URL, poll_seconds=POLL_SECONDS):
        self.studio_url = studio_url.rstrip("/")
        self.poll_seconds = max(0.03, float(poll_seconds))
        self.running = False
        self.task = None
        self.last_session_id = None

    @property
    def stage(self):
        return omni.usd.get_context().get_stage()

    def _ensure_scopes(self):
        stage = self.stage
        if stage is None:
            raise RuntimeError("No USD stage is open. Open PA2_Warehouse.usda first.")
        UsdGeom.Scope.Define(stage, Sdf.Path("/Warehouse/Actors"))
        UsdGeom.Scope.Define(stage, Sdf.Path("/Warehouse/Routes"))

    def _ensure_actor(self, worker_id):
        stage = self.stage
        name = _safe_name(worker_id)
        actor_path = Sdf.Path(f"/Warehouse/Actors/{name}")
        xform = UsdGeom.Xform.Get(stage, actor_path)
        if not xform:
            xform = UsdGeom.Xform.Define(stage, actor_path)
            capsule = UsdGeom.Capsule.Define(stage, actor_path.AppendChild("Body"))
            capsule.CreateAxisAttr("Y")
            capsule.CreateHeightAttr(5.0)
            capsule.CreateRadiusAttr(1.5)
            capsule.CreateDisplayColorAttr([Gf.Vec3f(*_STATUS_COLOR["IDLE"])])
            xform.GetPrim().CreateAttribute("wh:workerId", Sdf.ValueTypeNames.String).Set(str(worker_id))
        return xform

    def _set_actor_state(self, worker):
        x = worker.get("x")
        y = worker.get("y")
        if x is None or y is None:
            return
        xform = self._ensure_actor(worker.get("id", "picker"))
        api = UsdGeom.XformCommonAPI(xform)
        api.SetTranslate(Gf.Vec3d(float(x), ACTOR_Z, float(y)))
        prim = xform.GetPrim()
        prim.CreateAttribute("wh:status", Sdf.ValueTypeNames.String).Set(str(worker.get("status") or ""))
        prim.CreateAttribute("wh:taskId", Sdf.ValueTypeNames.String).Set(str(worker.get("task_id") or ""))
        prim.CreateAttribute("wh:location", Sdf.ValueTypeNames.String).Set(str(worker.get("location") or ""))
        prim.CreateAttribute("wh:destination", Sdf.ValueTypeNames.String).Set(str(worker.get("destination") or ""))
        body = UsdGeom.Capsule.Get(self.stage, prim.GetPath().AppendChild("Body"))
        if body:
            color = _STATUS_COLOR.get(str(worker.get("status") or "").upper(), (0.75, 0.75, 0.75))
            body.CreateDisplayColorAttr().Set([Gf.Vec3f(*color)])
        self._set_route(worker)

    def _set_route(self, worker):
        stage = self.stage
        name = _safe_name(worker.get("id", "picker"))
        path = Sdf.Path(f"/Warehouse/Routes/{name}")
        pts = worker.get("tour_route") or worker.get("route") or []
        points = []
        for p in pts:
            try:
                points.append(Gf.Vec3f(float(p["x"]), ROUTE_Z, float(p["y"])))
            except (KeyError, TypeError, ValueError):
                pass
        if len(points) < 2:
            if stage.GetPrimAtPath(path):
                stage.RemovePrim(path)
            return
        curves = UsdGeom.BasisCurves.Define(stage, path)
        curves.CreateTypeAttr("linear")
        curves.CreateBasisAttr("bezier")
        curves.CreateWrapAttr("nonperiodic")
        curves.CreatePointsAttr(points)
        curves.CreateCurveVertexCountsAttr([len(points)])
        curves.CreateWidthsAttr([0.8])
        curves.SetWidthsInterpolation("constant")
        curves.CreateDisplayColorAttr([Gf.Vec3f(0.95, 0.55, 0.10)])

    def apply_state(self, state):
        self._ensure_scopes()
        self.last_session_id = state.get("session_id")
        for worker in state.get("workers") or []:
            self._set_actor_state(worker)
        stage = self.stage
        wh = stage.GetPrimAtPath("/Warehouse") if stage else None
        if wh:
            wh.CreateAttribute("wh:simulationTimeMin", Sdf.ValueTypeNames.Double).Set(float(state.get("time_min") or 0.0))
            wh.CreateAttribute("wh:desTimeMin", Sdf.ValueTypeNames.Double).Set(float(state.get("des_time_min") or 0.0))
            wh.CreateAttribute("wh:liveSession", Sdf.ValueTypeNames.String).Set(str(state.get("session_id") or ""))

    async def _loop(self):
        print(f"[WarehouseLiveBridge] polling {self.studio_url}/api/omniverse/state")
        while self.running:
            try:
                state = await asyncio.to_thread(_get_json, self.studio_url + "/api/omniverse/state")
                self.apply_state(state)
            except Exception as exc:
                # A 404 before Start / Reset is expected. Keep waiting.
                print(f"[WarehouseLiveBridge] waiting: {exc}")
            await asyncio.sleep(self.poll_seconds)

    def start(self):
        if self.running:
            print("[WarehouseLiveBridge] already running")
            return
        self._ensure_scopes()
        self.running = True
        self.task = asyncio.ensure_future(self._loop())
        print("[WarehouseLiveBridge] started")

    def stop(self):
        self.running = False
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = None
        print("[WarehouseLiveBridge] stopped")


# Re-running this script in Script Editor replaces any previous bridge.
try:
    warehouse_live_bridge.stop()
except Exception:
    pass
warehouse_live_bridge = WarehouseLiveBridge()
warehouse_live_bridge.start()
