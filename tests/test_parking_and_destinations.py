from warehouse_des.parking import compile_parking
from warehouse_des.runtime.model import WarehouseOrder
from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime


GRAPH = {
    "nodes": [{"id": name, "type": kind, "x_ft": x, "y_ft": y}
              for name, kind, x, y in [("A", "intersection", 0, 0),
                                      ("J", "intersection", 10, 0),
                                      ("B", "rack_access", 20, 0),
                                      ("C", "rack_access", 30, 0),
                                      ("X", "intersection", 0, 20),
                                      ("Y", "intersection", 5, 20)]],
    "edges": [{"from": origin, "to": destination, "modes": ["forklift"]}
              for a, b in [("A", "J"), ("J", "B"), ("B", "C"), ("X", "Y")]
              for origin, destination in [(a, b), (b, a)]],
}


def bay(id, x, y, access, **fields):
    return {"id": id, "x_ft": x, "y_ft": y, "length_ft": 4, "width_ft": 2,
            "orientation_deg": 0, "clearance_ft": 0, "resource_types": ["forklift"],
            "access": access, **fields}


def test_parking_compiles_only_distinct_connected_bays_and_derives_capacity():
    zone = {"id": "ZONE", "x_ft": -3, "y_ft": -9, "width_ft": 16, "height_ft": 18,
            "resource_types": ["forklift"]}
    layout = {"parking_zones": [zone], "parking_positions": [
        bay("valid", 0, -4, {"node_id": "A"}, zone_id="ZONE"),
        bay("disabled", 0, -4, {"node_id": "A"}, enabled=False, zone_id="ZONE"),
        bay("overlap-1", 10, -4, {"node_id": "J"}),
        bay("overlap-2", 10, -3, {"node_id": "J"}, orientation_deg=45),
        bay("isolated", 0, 22, {"node_id": "X"}),
        bay("distant", 25, 15, {"node_id": "A"}),
        bay("duplicate", 0, 4, {}),
        bay("duplicate", 10, 4, {"node_id": "J"}),
        bay("bad", 5, 0, {}, zone_id="missing"),
        bay("ambiguous", 5, 3, {"x_ft": 5, "y_ft": 0}),
        bay("wrong-mode", 20, 4, {"node_id": "B"}),
        {**bay("negative", 20, -4, {"node_id": "B"}), "length_ft": -1},
    ]}
    layout["parking_positions"][-2]["resource_types"] = ["picker"]
    result = compile_parking(layout, GRAPH, {"forklifts": 6})
    assert [row["id"] for row in result["compiled"]] == ["valid"]
    assert result["compiled"][0]["node_id"] == "PARKING::valid"
    assert result["compiled"][0]["access_node_id"] == "A"
    assert result["zones"][0]["capacity"] == 1
    assert result["zones"][0]["position_ids"] == ["valid", "disabled"]
    assert result["summary"]["shortage"]["forklift"] == 5
    assert result["summary"]["overlapping_positions"] == 2
    reports = {row["id"]: " ".join(row["errors"]) for row in result["positions"]}
    for id, error in [("isolated", "executable route"), ("distant", "too far"),
                      ("duplicate", "duplicate"), ("bad", "Unknown parking zone"),
                      ("ambiguous", "Ambiguous"), ("wrong-mode", "eligible resource"),
                      ("negative", "dimensions")]:
        assert error in reports[id]
    assert compile_parking({}, GRAPH)["summary"]["compiled_positions"] == 0


def test_zone_path_access_derives_stable_bays_and_reports_blocked_zone():
    graph = {**GRAPH, "edges": [{**edge, "path_id": "main"} for edge in GRAPH["edges"]]}
    zone = {"id": "ZONE", "name": "Receiving", "x_ft": -17, "y_ft": 3,
            "width_ft": 34, "height_ft": 22, "resource_types": ["forklift"],
            "access": {"path_id": "main", "x_ft": 0, "y_ft": 0}}
    layout = {"parking_zones": [zone]}
    first = compile_parking(layout, graph)
    assert first == compile_parking(layout, {**graph, "edges": list(reversed(graph["edges"]))})
    assert first["summary"]["authored_positions"] == 0
    assert len(first["compiled"]) >= 2
    assert all(bay["generated"] and bay["access_node_id"] == "A" for bay in first["compiled"])
    assert len({bay["node_id"] for bay in first["compiled"]}) == len(first["compiled"])
    blocked = compile_parking({**layout, "walls": [{"a": [-18, 2], "b": [18, 2]}]}, graph)
    assert not blocked["compiled"]
    assert "crosses a rack, wall" in blocked["zones"][0]["connection_errors"][0]
    disconnected = compile_parking(layout, GRAPH)
    assert not disconnected["compiled"]
    assert "Reconnect" in disconnected["zones"][0]["connection_errors"][0]


def test_forklift_destination_tracks_multiple_picks_stop_dwell_drop_and_idle():
    config = {
        "name": "destination", "seed": 1, "physical_mode": "strict",
        "physical_network": {"nodes": [{"id": n["id"], "x": n["x_ft"], "y": n["y_ft"]}
                                       for n in GRAPH["nodes"][:4]],
                             "edges": [{"id": a+b, "a": a, "b": b, "distance_ft": 10,
                                        "allowed_modes": ["forklift"], "bidirectional": True}
                                       for a, b in [("A", "J"), ("J", "B"), ("B", "C")]]},
        "resources": {"forklift": {"capacity": 1}},
        "release": {"mode": "continuous"}, "task_generation": {"mode": "discrete_order"},
        "dispatch": {"mode": "fifo"},
        "picking": {"actor_type": "forklift", "start_location": "A", "return_to": "A",
                    "pick_seconds_per_stop": 1, "drop_seconds_per_task": 1},
        "travel": {"forklift_speed_ft_per_sec": 6},
        "traffic": {"enabled": True, "control_points": [
            {"id": "STOP", "node_id": "J", "stop_seconds": 4, "approach_speed_mph": 2}]},
        "operational_destinations": {"A": {"id": "DROP-01", "name": "Drop 01", "type": "DROP_ZONE"}},
    }
    runtime = ConcurrentWarehouseRuntime(config)
    order = WarehouseOrder("ORD", 0, ["B", "C"], attributes={
        "wm_rows": [{"source_bin": "B-01"}, {"source_bin": "C-01"}]})
    runtime.prepare([order])
    stopped = []
    while runtime.env.q:
        runtime.env.step()
        worker = runtime.live_snapshot()["workers"][0]
        if worker["status"] == "STOPPED AT TRAFFIC CONTROL":
            assert worker["current_job_id"]
            assert worker["immediate_navigation_node_id"] == "J"
            stopped.append(worker["operational_destination"]["destination_id"])
    destinations = [event["operational_destination"] for event in runtime.log
                    if event["event"] == "TRAVEL_BEGIN"]
    assert [(d["destination_type"], d["destination_id"], d["destination_node_id"])
            for d in destinations] == [("PICK_BIN", "B-01", "B"), ("PICK_BIN", "C-01", "C"),
                                        ("DROP_ZONE", "DROP-01", "A")]
    assert set(stopped) == {"B-01", "DROP-01"}
    assert worker["operational_destination"] is None
