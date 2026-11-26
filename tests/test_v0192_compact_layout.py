
from pathlib import Path
def s(): return Path("studio/static/lane_showcase.html").read_text()
def test_independent_columns():
    x=s(); assert 'class="leftcol"' in x and 'class="rightcol"' in x
def test_left_widgets_under_floor():
    x=s()
    assert x.index('class="card floorwrap"') < x.index('class="leftwidgets"')
    assert x.index('class="leftwidgets"') < x.index('>Legend</h3>')
def test_right_metrics_preserved():
    x=s(); assert '>Key Metrics</h3>' in x and '>Event Stream</h3>' in x and '>Selected Entity</h3>' in x
def test_simulation_features_preserved():
    x=s(); assert 'id="demandBtn"' in x and 'id="resourcesBtn"' in x and 'processDemand(sd)' in x
