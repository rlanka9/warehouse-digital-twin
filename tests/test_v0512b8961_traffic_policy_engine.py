from warehouse_des.core import Environment
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.physical.traffic import TrafficManager
from warehouse_des.control_points import control_points_for_layout, map_control_points

class W: 
    def __init__(self,i): self.id=i

def tiny_net():
    return WarehouseNetwork.from_dict({
      'nodes':[{'id':'A','x':0,'y':0},{'id':'J','x':10,'y':0},{'id':'B','x':20,'y':0}],
      'edges':[{'id':'E1','a':'A','b':'J','distance_ft':10,'bidirectional':False,'allowed_modes':['forklift']},
               {'id':'E2','a':'J','b':'B','distance_ft':10,'bidirectional':False,'allowed_modes':['forklift']}]
    })

def test_stop_control_point_enforced():
    env=Environment(); events=[]; net=tiny_net()
    tm=TrafficManager(env,net,{'policies':{'junction_stop_seconds':2},'control_points':[{'id':'TC1','node_id':'J','rule_type':'stop','stop_seconds':3,'enabled':True}]},lambda e,**k: events.append((e,k,env.now)))
    def p(): yield from tm.edge(W('F1'),'E1','forklift',5,'A','J')
    env.process(p()); env.run()
    assert any(e[0]=='TRAFFIC_CONTROL_STOP_BEGIN' for e in events)
    assert any(e[0]=='TRAFFIC_CONTROL_STOP_COMPLETE' for e in events)
    assert env.now >= 3/60 + 10/5/60

def test_minimum_separation_creates_headway_clearance():
    env=Environment(); events=[]; net=tiny_net()
    tm=TrafficManager(env,net,{'policies':{'minimum_separation_m':3}},lambda e,**k: events.append((e,k,env.now)))
    def p(): yield from tm.edge(W('F1'),'E1','forklift',5,'A','J')
    env.process(p()); env.run()
    assert any(e[0]=='HEADWAY_CLEARANCE_BEGIN' for e in events)
    assert tm.min_separation_ft > 9.8
    assert tm.policy_wait_minutes['HEADWAY'] > 0


def test_stop_at_arrival_caps_planned_motion_and_repeats_per_traversal():
    env = Environment()
    events = []
    point = {"id": "STOP", "node_id": "J", "stop_seconds": 4, "approach_speed_mph": 2}
    manager = TrafficManager(env, tiny_net(), {"control_points": [point]},
                             lambda event, **data: events.append((env.now, event, data)))
    worker = W("F1")
    worker.current_job_id = "job"

    def route():
        yield from manager.edge(worker, "E1", "forklift", 10, "A", "J", duration_sec=1)
        yield from manager.edge(worker, "E2", "forklift", 10, "J", "B")
        yield from manager.edge(worker, "E1", "forklift", 10, "A", "J", duration_sec=1)

    env.process(route())
    env.run()
    approach_edges = [data for _, event, data in events if event == "EDGE_ENTER" and data["to_node"] == "J"]
    assert len(approach_edges) == 2
    assert all(abs(row["duration_sec"] - 10 / (2 * 1.46667)) < 1e-6 for row in approach_edges)
    begins = [(time, row) for time, event, row in events if event == "TRAFFIC_CONTROL_STOP_BEGIN"]
    ends = [time for time, event, _ in events if event == "TRAFFIC_CONTROL_STOP_COMPLETE"]
    assert len(begins) == len(ends) == 2
    assert all(row["node_id"] == "J" and row["job_id"] == "job" for _, row in begins)
    for edge, (begin, _), end in zip(approach_edges, begins, ends):
        assert abs(edge["end_min"] - begin) < 1e-9
        assert abs((end - begin) * 60 - 4) < 1e-9
    assert worker.current_job_id == "job"


def test_control_mapping_reports_conflicts_ambiguity_distance_and_incompatible_nodes():
    nodes = [{"id": name, "kind": "intersection", "x": x, "y": 0}
             for name, x in (("A", 0), ("J", 10), ("K", 14), ("X", 25), ("D", 40))]
    edges = [{"a": "A", "b": end, "allowed_modes": [mode]}
             for end, mode in (("J", "forklift"), ("K", "forklift"), ("X", "picker"), ("D", "forklift"))]
    points = [
        {"id": "one", "x_ft": 10, "y_ft": 0},
        {"id": "two", "x_ft": 11, "y_ft": 0},
        {"id": "ambiguous", "x_ft": 12, "y_ft": 0},
        {"id": "far", "x_ft": 100, "y_ft": 0},
        {"id": "walking", "x_ft": 25, "y_ft": 0},
        {"id": "disconnected", "x_ft": 40, "y_ft": 0},
        {"id": "disabled", "x_ft": 14, "y_ft": 0, "enabled": False},
        {"id": "zero", "x_ft": 13, "y_ft": 0, "node_id": "K", "stop_seconds": 0, "approach_speed_mph": 0},
    ]
    result = map_control_points(points, nodes, edges, {"A", "J", "K", "X"}, "warehouse",
                                {"junction_stop_seconds": 4, "approach_speed_mph": 2})
    one, two, ambiguous, far, walking, disconnected, disabled, zero = result
    assert one["mapping_error"] == two["mapping_error"]
    assert "Conflicting" in one["mapping_error"]
    assert "Ambiguous" in ambiguous["mapping_error"]
    assert "more than" in far["mapping_error"]
    assert "vehicle-compatible" in walking["mapping_error"]
    assert "reachable" in disconnected["mapping_error"]
    assert not disabled["mapped"] and not disabled["mapping_error"]
    assert zero["mapped"] and zero["warehouse_id"] == "warehouse"
    assert (zero["x_ft"], zero["compiled_x_ft"], zero["mapping_distance_ft"]) == (13, 14, 1)
    assert (zero["stop_seconds"], zero["approach_speed_mph"]) == (0, 0)
    assert (one["stop_seconds"], one["approach_speed_mph"]) == (4, 2)


def test_authoritative_point_edits_win_over_an_outdated_compiled_copy():
    old_graph = [{"id": "stop", "x_ft": 10, "y_ft": 0, "stop_seconds": 4, "enabled": True}]
    assert control_points_for_layout({}, old_graph) == old_graph
    assert control_points_for_layout({"traffic_policy_points": []}, old_graph) == []
    disabled = control_points_for_layout({
        "canvas": {"feet_per_px": 2},
        "traffic_policy_points": [{"id": "stop", "x": 5, "y": 0, "enabled": False, "stop_seconds": 0}],
    }, old_graph)
    assert disabled[0]["enabled"] is False
    assert (disabled[0]["x_ft"], disabled[0]["stop_seconds_override"]) == (10, 0)


def test_zero_disabled_and_off_route_points_add_no_dwell():
    env = Environment()
    events = []
    manager = TrafficManager(env, tiny_net(), {"policies": {"junction_stop_seconds": 4, "approach_speed_mph": 2},
        "control_points": [
            {"id": "zero", "node_id": "J", "stop_seconds": 0, "approach_speed_mph": 0},
            {"id": "disabled", "node_id": "B", "enabled": False},
            {"id": "elsewhere", "node_id": "A"},
        ]}, lambda event, **data: events.append((event, data)))

    def route():
        yield from manager.edge(W("F"), "E1", "forklift", 10, "A", "J", duration_sec=1)
        yield from manager.edge(W("F"), "E2", "forklift", 10, "J", "B", duration_sec=1)

    env.process(route())
    env.run()
    assert [row["control_point_id"] for event, row in events if event == "TRAFFIC_CONTROL_APPROACH"] == ["zero"]
    assert not any(event == "TRAFFIC_CONTROL_STOP_BEGIN" for event, _ in events)
    assert all(row["duration_sec"] == 1 for event, row in events if event == "EDGE_ENTER")
    assert [(point["id"], point["activation_count"], point["stop_dwell_seconds"])
            for point in manager.control_point_snapshot()] == [("zero", 1, 0), ("elsewhere", 0, 0)]

def test_designer_compiles_traffic_policy_schema():
    # Structural assertions against source package are enough here; full Designer package tests cover compile path.
    import pathlib
    text=pathlib.Path('studio/static/travel_path_designer.html').read_text()
    assert 'minimum_separation_m' in text
    assert 'traffic_policy_points' in text
    assert 'Place Stop / Yield Control Point' in text
    d=pathlib.Path('warehouse_des/designer.py').read_text()
    assert 'traffic_policies' in d and 'control_points' in d

def test_simulation_ui_exposes_policy_states():
    import pathlib
    text=pathlib.Path('studio/static/network_simulation.html').read_text()
    assert 'STOPPED AT TRAFFIC CONTROL' in text
    assert 'CLEARING HEADWAY' in text
