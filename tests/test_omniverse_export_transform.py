from pathlib import Path
from warehouse_des.omniverse.exporter import export_usda

def test_usd_translation_precedes_scale_and_is_y_up(tmp_path):
    layout = {
        "fidelity": "CALIBRATED_SCHEMATIC",
        "bounds": {"min_x": 0, "max_x": 920, "min_y": 0, "max_y": 690},
        "zones": [], "rack_blocks": [], "service_areas": [],
    }
    out = export_usda(layout, tmp_path / "test.usda")
    txt = Path(out).read_text(encoding="utf-8")
    assert 'uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:scale"]' in txt
    assert 'upAxis = "Y"' in txt
    assert 'double3 xformOp:translate = (460.0, -0.5, 345.0)' in txt
    assert 'double3 xformOp:scale = (920, 1, 690)' in txt
