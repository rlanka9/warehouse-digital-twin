from pathlib import Path
import pytest
from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime
from warehouse_des.runtime.model import WarehouseOrder


def _cfg():
    return {
        "name":"bin-route-invariant","seed":1,
        "resources":{"picker":{"capacity":1}},
        "release":{"mode":"continuous"},
        "task_generation":{"mode":"discrete_order","bin_catalog":[{
            "bin_name":"P086501","generated_name":"P086501","access_node":"RACK:RF::PA::P::A08::A8::LEFT:B33:A",
            "authoritative_access_node_id":"ACCESS::PA2:500:P086501","physical_aisle_id":"PA::P::A08",
            "rack_id":"RF::PA::P::A08::A8::LEFT","rack_name":"A08 LEFT","bay":33,"level":1,
        }]},
        "dispatch":{"mode":"fifo"},
        "picking":{"actor_type":"picker","start_location":"DISPATCH","pick_seconds_per_stop":1,"return_to":None},
        "travel":{"picker_speed_ft_per_sec":4,"default_leg_ft":10},
        "traffic":{"enabled":False},"cost":{},
    }


def _order(stop):
    return WarehouseOrder(
        "0043",0,[stop],
        attributes={"source":"SAP_WM","wm_rows":[{
            "source_bin":"P086501","material":"MAT-1",
            "source_access_node_id":"ACCESS::PA2:500:P086501",
            "source_executable_access_node_id":"RACK:RF::PA::P::A08::A8::LEFT:B33:A",
            "source_physical_aisle_id":"PA::P::A08",
        }]},
    )


def test_p086501_bin_route_mapping_passes_and_is_emitted():
    rt=ConcurrentWarehouseRuntime(_cfg())
    rt.run([_order("RACK:RF::PA::P::A08::A8::LEFT:B33:A")])
    ev=next(e for e in rt.log if e.get("event")=="BIN_ROUTE_VALIDATED")
    assert ev["source_bin"]=="P086501"
    assert ev["authoritative_access_node_id"]=="ACCESS::PA2:500:P086501"
    assert ev["expected_executable_access_node_id"]=="RACK:RF::PA::P::A08::A8::LEFT:B33:A"
    assert ev["actual_route_destination"]==ev["expected_executable_access_node_id"]
    assert ev["physical_aisle_id"]=="PA::P::A08"


def test_wrong_route_destination_is_hard_blocked():
    rt=ConcurrentWarehouseRuntime(_cfg())
    with pytest.raises(Exception, match="BIN_ROUTE_MISMATCH"):
        rt.run([_order("RACK:WRONG:B1:A")])
    ev=next(e for e in rt.log if e.get("event")=="BIN_ROUTE_MISMATCH")
    assert ev["source_bin"]=="P086501"
    assert ev["expected_executable_access_node_id"]!=ev["actual_route_destination"]
    assert "ROUTE_DESTINATION_DIFFERS_FROM_BIN_MAPPING" in ev["reason"]


def test_live_inspector_exposes_all_three_mapping_layers():
    html=(Path(__file__).parents[1]/"studio"/"static"/"network_simulation.html").read_text(encoding="utf-8")
    assert "BIN_ROUTE_VALIDATED" in html
    assert "BIN_ROUTE_MISMATCH" in html
    assert "Authoritative access:" in html
    assert "Expected executable access:" in html
    assert "Actual route destination:" in html
    assert "Mapping check:" in html
