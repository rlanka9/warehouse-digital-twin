
from pathlib import Path
def s(): return Path("studio/static/lane_showcase.html").read_text()
def test_main_grid_does_not_stretch_floor():
    assert 'grid-template-columns:minmax(760px,1fr) 340px;gap:8px;padding:8px;align-items:start' in s()
def test_floor_card_sizes_to_content():
    assert '.floorwrap{padding:5px;align-self:start;height:max-content}' in s()
def test_demand_engine_preserved():
    x=s()
    assert 'id="demandBtn"' in x and 'processDemand(sd)' in x
def test_resource_layer_preserved():
    assert 'id="resourcesBtn"' in s()
