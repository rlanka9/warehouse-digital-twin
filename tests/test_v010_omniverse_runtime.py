from pathlib import Path

def test_runtime_bootstrap_has_camera_lights_and_live_bridge():
    txt = Path("omniverse_pa2_runtime.py").read_text(encoding="utf-8")
    assert "/Warehouse/Cameras/Overview" in txt
    assert "/Warehouse/Lights/Sun" in txt
    assert "/Warehouse/Lights/Fill" in txt
    assert "get_active_viewport" in txt
    assert "omniverse_live_adapter.py" in txt
    assert "/api/omniverse/state" in txt

def test_runtime_documents_y_up_contract():
    txt = Path("omniverse_pa2_runtime.py").read_text(encoding="utf-8")
    assert "warehouse (X, Y, height) -> USD (X, height, Y)" in txt
    assert 'expected Y-up stage' in txt
