
from warehouse_des.physical.operational_lanes import *
def test_39_aisles():
    t=PA2OperationalTraffic()
    assert len(t.aisles)==39
    assert all(x in t.aisles for x in ["E00","E08","W01","W13","P01","P09","R01","R08"])
def test_no_passing():
    t=PA2OperationalTraffic()
    assert t.request_aisle("W07","P01")
    assert not t.request_aisle("W07","P02")
    assert t.aisles["W07"].queue==["P02"]
    assert t.release_aisle("W07","P01")=="P02"
def test_opposing_main_lanes():
    t=PA2OperationalTraffic()
    c=t.corridors["EW_MAIN"]
    assert c.forward.direction=="EAST" and c.reverse.direction=="WEST"
def test_picker_and_forklift_can_use_directional_lane():
    lane=DirectionalLane("L","EAST",2)
    assert lane.enter(Actor("P01","PICKER"))
    assert lane.enter(Actor("FL01","FORKLIFT"))
