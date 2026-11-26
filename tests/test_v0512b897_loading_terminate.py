from pathlib import Path

HTML = Path("studio/static/travel_path_designer.html").read_text()

def test_loading_role_and_terminate_controls_present():
    assert '<option value="loading">Loading</option>' in HTML
    assert 'id="oTerminate"' in HTML
    assert 'Terminate material / order flow here' in HTML

def test_terminal_operational_zone_keeps_resource_output_port():
    assert "return[{id:o.id+':in'" in HTML and "{id:o.id+':out'" in HTML
    assert "connected_output:!!states.out,material_flow_terminated:!!o.terminate" in HTML

def test_loading_terminal_can_satisfy_ship_validation():
    assert "x.terminate&&(x.role==='loading'||x.role==='shipping')" in HTML
    assert "ops:(model.operational_zones||[]).filter" in HTML
