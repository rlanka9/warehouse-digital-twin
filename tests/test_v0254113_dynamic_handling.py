from pathlib import Path
from warehouse_des.designer import compile_runtime_package

def test_dynamic_handling_controls_present():
    html=(Path(__file__).resolve().parents[1]/"studio/static/network_simulation.html").read_text()
    for x in ["cfgDefaultPickTime","cfgDropTime","cfgLevel1","cfgLevel10","readHandlingConfig"]:
        assert x in html

def test_runtime_has_level_and_drop_service():
    src=(Path(__file__).resolve().parents[1]/"warehouse_des/runtime/runtime.py").read_text()
    assert 'pick_seconds_by_level' in src
    assert 'DROP_START' in src and 'DROP_COMPLETE' in src
    assert 'service_seconds=pick_seconds' in src
