import pytest

from warehouse_des.parking import compile_parking
from warehouse_des.physical.occupancy import compile_profiles
from warehouse_des.runtime import ConcurrentWarehouseRuntime
from warehouse_des.runtime.model import WarehouseOrder
from warehouse_des.runtime.parking import _near_overlap


def parking_scenario(count=2, *, strategy="RETURN_TO_HOME", positions=None, profile=True):
    nodes = [{"id": f"J{i}", "x_ft": 24*i, "y_ft": 0, "type": "intersection"} for i in range(7)]
    edges = [{"id": f"E{i}{j}", "from": f"J{i}", "to": f"J{j}", "modes": ["forklift"]}
             for i in range(6) for i, j in [(i, i+1), (i+1, i)]]
    graph = {"nodes": nodes, "edges": edges}
    bays = [{"id": f"PARK-{i+1:03d}", "x_ft": 24*i, "y_ft": -12,
             "length_ft": 10, "width_ft": 5, "orientation_deg": 90, "clearance_ft": .5,
             "resource_types": ["forklift"], "access": {"node_id": f"J{i}"}}
            for i in range(6)]
    if positions:
        positions(bays)
    supply = {"forklifts": count, "parking_idle_strategy": strategy,
              "physical_profiles": {"forklift": {"envelope_model": "centered_maximum",
                                                 "length_ft": 6, "width_ft": 3}} if profile else {}}
    report = compile_parking({"parking_positions": bays}, graph, supply)
    return {
        "physical_mode": "strict",
        "physical_network": {
            "nodes": [{"id": n["id"], "x": n["x_ft"], "y": n["y_ft"]} for n in nodes] + [
                {"id": b["node_id"], "x": b["x_ft"], "y": b["y_ft"], "kind": "parking_position"}
                for b in report["compiled"]],
            "edges": [{"id": e["id"], "a": e["from"], "b": e["to"], "distance_ft": 24,
                       "allowed_modes": e["modes"], "bidirectional": False} for e in edges] +
            [b["connection"] for b in report["compiled"]],
        },
        "parking": report,
        "resources": {"forklift": {"capacity": count}},
        "picking": {"actor_type": "forklift", "start_location": "J0", "return_to": "J5",
                    "pick_seconds_per_stop": 1, "drop_seconds_per_task": 1},
        "travel": {"forklift_speed_ft_per_sec": 6},
        "release": {"mode": "continuous"},
        "traffic": {"physical_profiles": compile_profiles(supply),
                    "control_points": [{"id": "STOP", "node_id": "J6",
                                        "stop_seconds": 4, "approach_speed_mph": 2}]},
    }


@pytest.mark.parametrize("count", [2, 4, 6, 7])
def test_fleet_parks_at_unique_physical_nodes(count):
    runtime = ConcurrentWarehouseRuntime(parking_scenario(count))
    runtime.prepare([])
    state = runtime.live_snapshot()
    parked = [worker for worker in state["workers"] if worker["status"] == "PARKED"]
    assert len(parked) == min(count, 6)
    assert len({w["position"]["node_id"] for w in parked}) == len(parked)
    assert {w["position"]["orientation_deg"] for w in parked} == {90}
    assert state["parking"]["counts"]["OCCUPIED"] == len(parked)
    assert len(state["parking"]["unallocated_resources"]) == max(0, count - 6)


def test_parked_forklift_leaves_for_wms_and_returns_after_queued_work():
    runtime = ConcurrentWarehouseRuntime(parking_scenario(1))
    runtime.prepare([WarehouseOrder("FIRST", 0, ["J6"]), WarehouseOrder("SECOND", 0, ["J6"])])
    runtime.advance_to(30)
    assert len(runtime.order_completed_at) == 2
    events = runtime.log
    departures = [e for e in events if e["event"] == "PARKING_DEPARTED"]
    returns = [e for e in events if e["event"] == "PARKING_RETURN_COMPLETE"]
    assert len(departures) == len(returns) == 1
    assert departures[0]["edge_id"] == "PARKING::PARK-001"
    assert returns[0]["time_min"] > max(e["time_min"] for e in events if e["event"] == "TASK_COMPLETE")
    assert runtime.live_snapshot()["workers"][0]["status"] == "PARKED"
    assert runtime.summary()["parking"]["metrics"]["parking_return_distance_ft"] > 0
    assert sum(e["event"] == "TRAFFIC_CONTROL_STOP_COMPLETE" for e in events) == 2


def test_disabled_incompatible_and_unreachable_positions_are_explicit():
    def modify(bays):
        bays[0]["width_ft"] = 2
        bays[1]["enabled"] = False
        bays[2]["access"]["node_id"] = "UNKNOWN"
        bays[3]["resource_types"] = ["amr"]
        bays[4]["orientation_deg"] = 0
        bays[5]["dedicated_resource_id"] = "FORKLIFT-001"

    runtime = ConcurrentWarehouseRuntime(parking_scenario(2, positions=modify))
    runtime.prepare([])
    parking = runtime.live_snapshot()["parking"]
    assert parking["assignments"] == {"FORKLIFT-001": "PARK-006"}
    assert list(parking["unallocated_resources"]) == ["FORKLIFT-002"]
    assert parking["counts"]["DISABLED"] == 5
    by_id = {bay["id"]: bay for bay in parking["positions"]}
    assert "do not fit" in by_id["PARK-001"]["execution_validation"]["mode_errors"]["forklift"][0]
    assert "Access node UNKNOWN" in by_id["PARK-003"]["errors"][0]
    assert "Align the bay" in by_id["PARK-005"]["execution_validation"]["errors"][0]
    missing = ConcurrentWarehouseRuntime(parking_scenario(1, profile=False))
    missing.prepare([])
    assert missing.live_snapshot()["parking"]["counts"]["OCCUPIED"] == 0
    assert "Physical resource profiles" in missing.parking.validation["PARK-001"]["mode_errors"]["forklift"][0]


def test_departure_retains_bay_during_a_blocked_access_junction():
    runtime = ConcurrentWarehouseRuntime(parking_scenario(1))
    runtime.prepare([WarehouseOrder("ONE", 0, ["J6"])])
    traffic = runtime.traffic

    def block_access():
        req = yield traffic.jr["J0"].request()
        traffic.junction_owner["J0"] = "blocker"
        yield runtime.env.timeout(1)
        traffic._release_junction("J0", "blocker", req)

    runtime.env.process(block_access())
    runtime.advance_to(.8)
    state = runtime.live_snapshot()
    assert state["workers"][0]["current_job_id"] == "T-ONE"
    assert state["parking"]["counts"]["OCCUPIED"] == 1
    assert state["parking"]["waiting"]["FORKLIFT-001"]["blocking_resource"] == "blocker"
    worker = runtime.workers[0]
    assert not runtime.parking.reserve(worker, "PARK-002")
    assert runtime.parking.owners == {"PARK-001": worker.id}
    runtime.advance_to(30)
    assert runtime.parking.owners == {"PARK-001": worker.id}
    assert runtime.parking.metrics["parking_access_wait_minutes"] == pytest.approx(1)


def test_stay_strategy_leaves_worker_at_last_location_except_no_blocking_node():
    for no_blocking in (False, True):
        config = parking_scenario(1, strategy="STAY_AT_LAST_ELIGIBLE_LOCATION")
        next(n for n in config["physical_network"]["nodes"] if n["id"] == "J5")["no_blocking"] = no_blocking
        runtime = ConcurrentWarehouseRuntime(config)
        runtime.prepare([WarehouseOrder("ONE", 0, ["J6"])])
        runtime.advance_to(30)
        worker = runtime.workers[0]
        assert worker.location == ("PARKING::PARK-001" if no_blocking else "J5")
        assert runtime.parking.metrics["returns_completed"] == int(no_blocking)
    unavailable = parking_scenario(1, profile=False)
    unavailable["physical_network"]["nodes"][0]["no_blocking"] = True
    with pytest.raises(ValueError, match="dispatch at J0 prohibits stationary resources"):
        ConcurrentWarehouseRuntime(unavailable).prepare([])


def test_job_released_during_return_waits_until_resource_is_parked():
    runtime = ConcurrentWarehouseRuntime(parking_scenario(1))
    runtime.prepare([WarehouseOrder("FIRST", 0, ["J6"]), WarehouseOrder("DURING-RETURN", .9, ["J6"])])
    runtime.advance_to(30)
    first_return = next(e["time_min"] for e in runtime.log if e["event"] == "PARKING_RETURN_COMPLETE")
    starts_return = next(e["time_min"] for e in runtime.log if e["event"] == "PARKING_RESERVED")
    next_assignment = next(e["time_min"] for e in runtime.log if e["event"] == "ORCHESTRATOR_JOB_ASSIGNED"
                           and e["task_id"] == "T-DURING-RETURN")
    assert starts_return < .9 < first_return <= next_assignment
    assert len(runtime.order_completed_at) == 2


def test_job_ending_in_controlled_aisle_returns_and_releases_on_exit():
    config = parking_scenario(1, strategy="STAY_AT_LAST_ELIGIBLE_LOCATION")
    config["picking"]["return_to"] = None
    for edge in config["physical_network"]["edges"]:
        if {edge["a"], edge["b"]} == {"J5", "J6"}:
            edge["control_group"] = "AISLE::A01"
            edge["control_capacity"] = 1
    runtime = ConcurrentWarehouseRuntime(config)
    runtime.prepare([WarehouseOrder("FIRST", 0, ["J6"])])
    runtime.advance_to(30)
    lifecycle = [e["event"] for e in runtime.log if e["event"] in
                 {"TASK_COMPLETE", "PARKING_RESERVED", "CONTROL_AISLE_EXIT", "PARKING_RETURN_COMPLETE"}]
    assert lifecycle == ["TASK_COMPLETE", "PARKING_RESERVED", "CONTROL_AISLE_EXIT", "PARKING_RETURN_COMPLETE"]
    assert not runtime.traffic.control_owner


def test_clearance_overlap_is_detected_at_bay_corners():
    assert _near_overlap((0, 0, 4, 4, 0, 1), (5.9, 5.9, 4, 4, 0, 1))
