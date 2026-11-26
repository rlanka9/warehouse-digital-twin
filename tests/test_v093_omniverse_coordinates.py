from pathlib import Path
from warehouse_des.omniverse.exporter import export_usda

def test_v093_zone_maps_to_xz_ground_plane(tmp_path):
    layout = {
        "fidelity": "CALIBRATED_SCHEMATIC",
        "bounds": {"min_x": 0, "max_x": 920, "min_y": 0, "max_y": 690},
        "zones": [{"zone": "W", "min_x": 420, "max_x": 620, "min_y": 350, "max_y": 650}],
        "rack_blocks": [], "service_areas": [],
    }
    out = export_usda(layout, tmp_path / "pa2.usda")
    txt = Path(out).read_text(encoding="utf-8")
    assert 'double3 xformOp:translate = (520.0, 0.1, 500.0)' in txt
    assert 'double3 xformOp:scale = (200, 0.2, 300)' in txt

def test_live_adapter_uses_same_y_up_mapping():
    txt = Path("omniverse_live_adapter.py").read_text(encoding="utf-8")
    assert 'capsule.CreateAxisAttr("Y")' in txt
    assert 'Gf.Vec3d(float(x), ACTOR_Z, float(y))' in txt
    assert 'Gf.Vec3f(float(p["x"]), ROUTE_Z, float(p["y"]))' in txt
