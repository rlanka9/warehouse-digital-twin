from pathlib import Path
from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime
from warehouse_des.runtime.model import WarehouseOrder


def _cfg():
    return {
        "name":"bin-label-test","seed":1,
        "resources":{"picker":{"capacity":1}},
        "release":{"mode":"continuous"},
        "task_generation":{"mode":"discrete_order"},
        "dispatch":{"mode":"fifo"},
        "picking":{"actor_type":"picker","start_location":"DISPATCH","pick_seconds_per_stop":1,"return_to":None},
        "travel":{"picker_speed_ft_per_sec":4,"default_leg_ft":10},
        "traffic":{"enabled":False},
        "cost":{},
    }


def test_wms_bin_metadata_reaches_pick_and_travel_events():
    order=WarehouseOrder(
        "450001",0,["ACCESS-A","ACCESS-B"],
        attributes={"wm_rows":[
            {"source_bin":"W011603","material":"MAT-A"},
            {"source_bin":"W011604","material":"MAT-B"},
        ]},
    )
    rt=ConcurrentWarehouseRuntime(_cfg())
    rt.run([order])
    starts=[e for e in rt.log if e.get("event")=="PICK_START"]
    assert [e.get("source_bin") for e in starts]==["W011603","W011604"]
    assert [e.get("material") for e in starts]==["MAT-A","MAT-B"]
    travels=[e for e in rt.log if e.get("event")=="TRAVEL_BEGIN"]
    assert [e.get("target_bin") for e in travels[:2]]==["W011603","W011604"]


def test_simulation_ui_renders_pick_bin_on_forklift_label():
    html=(Path(__file__).parents[1]/"studio"/"static"/"network_simulation.html").read_text(encoding="utf-8")
    assert "target_bin" in html
    assert "source_bin" in html
    assert "mode==='Minimal'?'':destinationLabel" in html
    assert "Pick bin:" in html
