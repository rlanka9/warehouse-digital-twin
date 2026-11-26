
from pathlib import Path
def test_picker_zone_and_queue():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert 'pzt.textContent="Pickers Zone"' in x
    assert "Orders Waiting" in x and "Pickers Idle" in x and "Pickers Working" in x
    assert "IDLE @ PICKERS ZONE" in x
def test_resource_lifecycle():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert "function enqueueOrder(source=" in x
    assert "function assign(o)" in x
    assert "function returnHome(o)" in x
    assert 'if(orderQueue.length){o.order=null;assign(o)}else{returnHome(o)}' in x
def test_picker_zone_smaller_than_pack():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert 'x:770,y:72,width:100,height:38' in x
    assert 'x:755,y:400,width:130,height:55' in x
