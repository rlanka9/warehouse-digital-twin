from pathlib import Path

HTML=Path(__file__).parents[1]/'studio/static/travel_path_designer.html'

def test_spatial_aisle_group_drag_is_wired():
    s=HTML.read_text()
    assert 'function beginSpatialAisleDrag(o,e)' in s
    assert "kind:'spatial_aisle'" in s
    assert "model.racks||[]).filter(r=>String(r.physical_aisle_id||'')===paid" in s
    assert "model.paths||[]).filter(p=>String(p.physical_aisle_id||'')===paid" in s
    assert "moveSpatialAisleDrag(objectDrag" in s
    assert "beginSpatialAisleDrag(r,e)" in s
    assert "beginSpatialAisleDrag(p,e)" in s
