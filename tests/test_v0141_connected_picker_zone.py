
from pathlib import Path
import json
def test_picker_zone_moved_north():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert 'x:770,y:72,width:100,height:38' in x
    assert 'PICKERS:[820,91]' in x and 'PICKERS:[820,353]' not in x
def test_zone_smaller_than_pack():
    c=json.loads(Path("config/spatial/pa2_operational_service_zones.json").read_text())
    p=c["service_zones"]["PICKERS"]; q=c["service_zones"]["PACK"]
    assert p["width"]*p["height"] < q["width"]*q["height"] and p["y"] < q["y"]
def test_lifecycle_connected():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert 'path:[PTS.PICKERS]' in x and 'function returnHome(o)' in x
    assert 'Picker Queue (at Pickers Zone)' in x
