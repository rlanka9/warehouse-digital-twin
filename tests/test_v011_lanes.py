
from warehouse_des.physical.lane_network import *
def test_route():
    n=build_pa2_showcase_network(); r=n.route("E_N","SHIP")
    assert r and r["distance_ft"]>0 and "PACK_LINK" in r["lanes"]
def test_capacity():
    n=LaneNetwork(); n.add_node(LaneNode("A",0,0)); n.add_node(LaneNode("B",10,0)); n.add_lane(Lane("L","A","B",capacity=1))
    assert n.enter("L","P1") and not n.enter("L","P2"); n.leave("L","P1"); assert n.enter("L","P2")
def test_congestion_cost():
    n=build_pa2_showcase_network(); a=n.route("E_N","SHIP")["travel_seconds"]; n.lanes["E_MAIN"].occupants=["P1","P2"]; b=n.route("E_N","SHIP")["travel_seconds"]; assert b>a
def test_showcase():
    from pathlib import Path
    t=Path("studio/static/lane_showcase.html").read_text()
    assert "PA2 Lane-Based Warehouse Simulation" in t and "+50% Volume" in t
