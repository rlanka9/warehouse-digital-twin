from pathlib import Path

HTML=Path(__file__).resolve().parents[1]/"studio"/"static"/"travel_path_designer.html"

def test_spatial_aisle_geometry_panel_present():
    s=HTML.read_text(encoding="utf-8")
    assert 'id="spatialAisleProps"' in s
    assert 'id="saLength"' in s
    assert 'id="saRackDepth"' in s
    assert 'id="saAisleWidth"' in s
    assert 'id="saMoveX"' in s and 'id="saMoveY"' in s
    assert 'Apply Aisle + Rack Geometry' in s

def test_spatial_adjustment_is_group_scoped():
    s=HTML.read_text(encoding="utf-8")
    assert 'function spatialAisleGroup(paid)' in s
    assert "model.racks.filter(r=>String(r.physical_aisle_id||'')===paid)" in s
    assert "model.paths.find(p=>String(p.physical_aisle_id||'')===paid)" in s
    assert 'function applySpatialAisleGeometry(paid)' in s
    assert 'regenerateRackAccess(r)' in s
