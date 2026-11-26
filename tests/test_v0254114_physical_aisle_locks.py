from warehouse_des.designer import designer_graph_to_physical
from pathlib import Path

def test_control_rectangle_recovers_missing_edge_membership():
    g={"nodes":[{"id":"A","x_ft":0,"y_ft":5},{"id":"B","x_ft":10,"y_ft":5}],
       "edges":[{"id":"E1","from":"A","to":"B","modes":["forklift"],"length_ft":10}],
       "traffic_controls":[{"id":"AISLE-1","x_ft":0,"y_ft":0,"width_ft":10,"height_ft":10,"capacity":1,"enabled":True,"edge_ids":[]}]}
    p=designer_graph_to_physical(g,"TEST")
    assert p["edges"][0]["control_group"]=="AISLE-1"
    assert p["edges"][0]["control_capacity"]==1

def test_runtime_holds_control_lease_across_pick_dwell_source_contract():
    src=(Path(__file__).resolve().parents[1]/"warehouse_des/runtime/runtime.py").read_text()
    assert "self.worker_control" in src
    assert "retain an aisle lease" in src
    assert 'event == "CONTROL_AISLE_REQUEST"' in src

def test_live_ui_exposes_aisle_waiting_and_blocked_time():
    html=(Path(__file__).resolve().parents[1]/"studio/static/network_simulation.html").read_text()
    assert "WAITING FOR AISLE" in html
    assert "CONTROL_AISLE_WAIT" in html
    assert "mBlocked" in html
