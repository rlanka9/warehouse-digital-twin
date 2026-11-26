
from pathlib import Path
from warehouse_des.physical.operational_lanes import PA2OperationalTraffic

def test_bottom_lane_removed_from_operational_model():
    t = PA2OperationalTraffic()
    assert "SOUTH_MAIN" not in t.corridors

def test_bottom_lane_not_rendered():
    x = Path("studio/static/lane_showcase.html").read_text()
    assert 'corridor(35,595,702,30,"H")' not in x
    assert '[[342,278]]' in x

def test_p_r_use_vertical_access_not_bottom_corridor():
    x = Path("studio/static/lane_showcase.html").read_text()
    assert "P_ACCESS" not in x and "R_ACCESS" not in x
    assert "SOUTH_C" not in x and "SOUTH_E" not in x
    assert "[a.x,610]" not in x

def test_ui_explicitly_documents_correction():
    x = Path("studio/static/lane_showcase.html").read_text()
    assert "bottom warehouse edge is NOT a picking lane" in x
