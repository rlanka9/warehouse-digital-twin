"""PA2 Warehouse Digital Twin runtime for NVIDIA Omniverse/Kit.

Run this script inside an Omniverse/Kit Script Editor.

It:
1. Opens the generated PA2_Warehouse.usda stage if needed.
2. Creates a warehouse overview camera and lights.
3. Selects the overview camera in the active viewport.
4. Starts the Warehouse Simulation Studio live bridge.
5. Keeps Python DES/Studio authoritative; Omniverse is the renderer.

The PA2 stage uses Y-up OpenUSD coordinates:
    warehouse (X, Y, height) -> USD (X, height, Y)
"""
from __future__ import annotations

import asyncio
from pathlib import Path
import runpy

import omni.usd
from pxr import Gf, Sdf, UsdGeom, UsdLux

try:
    from omni.kit.viewport.utility import get_active_viewport
except Exception:
    get_active_viewport = None

# -------- User-editable settings --------
STAGE_PATH = None  # None = use currently open stage.
LIVE_BRIDGE_SCRIPT = None  # None = omniverse_live_adapter.py beside this file.
WAREHOUSE_CENTER = Gf.Vec3d(460.0, 0.0, 345.0)
OVERVIEW_CAMERA = Gf.Vec3d(460.0, 760.0, 820.0)
CAMERA_FOCAL_LENGTH = 42.0
CAMERA_CLIPPING = Gf.Vec2f(0.1, 5000.0)
# ----------------------------------------


def _stage():
    return omni.usd.get_context().get_stage()


def _look_at_matrix(eye: Gf.Vec3d, target: Gf.Vec3d, up=Gf.Vec3d(0, 1, 0)):
    """Return camera transform looking from eye to target for a Y-up stage."""
    direction = (target - eye).GetNormalized()
    # USD camera looks down local -Z. Build an orthonormal camera frame.
    right = Gf.Cross(direction, up).GetNormalized()
    true_up = Gf.Cross(right, direction).GetNormalized()
    m = Gf.Matrix4d(1.0)
    m.SetRow(0, Gf.Vec4d(right[0], right[1], right[2], 0.0))
    m.SetRow(1, Gf.Vec4d(true_up[0], true_up[1], true_up[2], 0.0))
    m.SetRow(2, Gf.Vec4d(-direction[0], -direction[1], -direction[2], 0.0))
    m.SetRow(3, Gf.Vec4d(eye[0], eye[1], eye[2], 1.0))
    return m


def ensure_camera(stage):
    path = Sdf.Path("/Warehouse/Cameras/Overview")
    UsdGeom.Scope.Define(stage, Sdf.Path("/Warehouse/Cameras"))
    cam = UsdGeom.Camera.Define(stage, path)
    cam.CreateFocalLengthAttr(CAMERA_FOCAL_LENGTH)
    cam.CreateClippingRangeAttr(CAMERA_CLIPPING)
    cam.AddTransformOp().Set(_look_at_matrix(OVERVIEW_CAMERA, WAREHOUSE_CENTER))
    cam.GetPrim().CreateAttribute("wh:purpose", Sdf.ValueTypeNames.String).Set("PA2 warehouse overview")
    return str(path)


def ensure_lighting(stage):
    UsdGeom.Scope.Define(stage, Sdf.Path("/Warehouse/Lights"))

    sun = UsdLux.DistantLight.Define(stage, Sdf.Path("/Warehouse/Lights/Sun"))
    sun.CreateIntensityAttr(1800.0)
    sun.CreateAngleAttr(1.0)
    sun.AddRotateXYZOp().Set(Gf.Vec3f(-50.0, -30.0, 0.0))

    fill = UsdLux.DomeLight.Define(stage, Sdf.Path("/Warehouse/Lights/Fill"))
    fill.CreateIntensityAttr(500.0)


def set_active_camera(camera_path):
    if get_active_viewport is None:
        print("[PA2Runtime] viewport utility unavailable; select camera manually:", camera_path)
        return
    viewport = get_active_viewport()
    if viewport:
        viewport.set_active_camera(camera_path)
        print("[PA2Runtime] active camera:", camera_path)


async def open_stage_if_requested():
    if not STAGE_PATH:
        if _stage() is None:
            raise RuntimeError("No USD stage is open. Open exports/PA2_Warehouse.usda first.")
        return
    path = str(Path(STAGE_PATH).expanduser().resolve())
    print("[PA2Runtime] opening", path)
    await omni.usd.get_context().open_stage_async(path)


def start_live_bridge():
    # Script Editor runpy gives the bridge its own globals and preserves its async task.
    if LIVE_BRIDGE_SCRIPT:
        bridge_path = Path(LIVE_BRIDGE_SCRIPT)
    else:
        # In Script Editor __file__ may not exist, so first try current working directory.
        try:
            bridge_path = Path(__file__).resolve().with_name("omniverse_live_adapter.py")
        except Exception:
            bridge_path = Path.cwd() / "omniverse_live_adapter.py"
    if not bridge_path.exists():
        print("[PA2Runtime] live bridge not found:", bridge_path)
        print("[PA2Runtime] warehouse/camera are ready. Run omniverse_live_adapter.py separately.")
        return None
    ns = runpy.run_path(str(bridge_path))
    print("[PA2Runtime] live bridge loaded:", bridge_path)
    return ns.get("warehouse_live_bridge")


async def main():
    await open_stage_if_requested()
    stage = _stage()
    if stage is None:
        raise RuntimeError("No stage available.")

    # Confirm expected coordinate convention.
    up = UsdGeom.GetStageUpAxis(stage)
    print("[PA2Runtime] stage upAxis:", up)
    if str(up).upper() != "Y":
        print("[PA2Runtime] WARNING: expected Y-up stage from v0.9.3+")

    camera_path = ensure_camera(stage)
    ensure_lighting(stage)
    set_active_camera(camera_path)

    wh = stage.GetPrimAtPath("/Warehouse")
    if wh:
        wh.CreateAttribute("wh:runtime", Sdf.ValueTypeNames.String).Set("Warehouse Simulation Studio v0.10.0")

    bridge = start_live_bridge()
    print("[PA2Runtime] READY")
    print("[PA2Runtime] Studio controls DES time; Omniverse follows /api/omniverse/state")
    return bridge


# Re-running the script is safe: camera/lights are updated in place.
pa2_runtime_task = asyncio.ensure_future(main())
