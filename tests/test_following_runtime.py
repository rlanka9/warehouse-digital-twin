from types import SimpleNamespace

import pytest

from warehouse_des.core import Environment
from warehouse_des.physical.adapter import load_network
from warehouse_des.physical.following import motion_progress
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.physical.occupancy import EXCLUSIVE, FOLLOWING, compile_profiles
from warehouse_des.physical.traffic import TrafficManager
from warehouse_des.runtime import ConcurrentWarehouseRuntime
from warehouse_des.runtime.model import WorkerState

TEST_PROFILE = dict(length_ft=8, width_ft=3, front_overhang_ft=5, rear_overhang_ft=3,
                    loaded_front_ft=6, loaded_rear_ft=4, loaded_width_ft=3,
                    max_speed_ft_s=8, accel_ft_s2=2, service_decel_ft_s2=2,
                    turn_speed_ft_s=2, response_delay_s=1, minimum_clearance_ft=4)


def make_traffic(*, missing=False, stop=True):
    positions = {"W": -30, "A": 0, "M": 85, "B": 180, "E": 220}
    policy = {"mode": FOLLOWING, "resource_types": ["forklift"], "directions": "both",
              "corridor_width_ft": 5, "max_speed_ft_s": 8}
    edges = []
    for a, b in [("W", "A"), ("A", "M"), ("M", "B"), ("B", "E")]:
        for source, dest in [(a, b), (b, a)]:
            occupancy = ({"authored": FOLLOWING, "compiled": FOLLOWING, "enforced": EXCLUSIVE,
                          "policy": policy, "path_id": "main", "path_direction": "forward" if source == a else "reverse"}
                         if {a, b} <= {"A", "M", "B"} else {})
            edges.append(dict(id=source+dest, a=source, b=dest, distance_ft=abs(positions[b]-positions[a]),
                              bidirectional=False, allowed_modes=["forklift"], occupancy=occupancy))
    net = WarehouseNetwork.from_dict({"nodes": [dict(id=k, x=v, y=0) for k, v in positions.items()], "edges": edges})
    points = [dict(id="STOP", node_id="B", rule_type="stop", stop_seconds=4, approach_speed_mph=2)] if stop else []
    env, events = Environment(), []
    cfg = {"physical_profiles": compile_profiles({"physical_profiles": {"forklift": {} if missing else TEST_PROFILE}}),
           "control_points": points}
    manager = TrafficManager(env, net, cfg, lambda kind, **data: events.append((env.now, kind, data)))
    return env, manager, events


def test_following_authority_order_and_conflicts_are_safe_between_events():
    env, traffic, events = make_traffic()

    def drive(name, route, speed, loaded, delay=0):
        yield env.timeout(delay / 60)
        worker = SimpleNamespace(id=name, current_job_id=name)
        for a, b in zip(route, route[1:]):
            yield from traffic.edge(worker, a+b, "forklift", speed, a, b, loaded=loaded)

    def block_exit():
        req = yield traffic.jr["B"].request()
        yield env.timeout(70/60)
        traffic.jr["B"].release(req)

    env.process(block_exit())
    for name, speed, loaded, delay in [("lead", 4, True, 0), ("middle", 8, False, 1), ("last", 7, True, 2)]:
        env.process(drive(name, "AMBE", speed, loaded, delay))
    env.process(drive("opposite", "BMAW", 6, True, 4))
    env.run(max_events=10000)
    entries = {d["worker_id"]: t for t, kind, d in events if kind == "FOLLOWING_ENTRY"}
    exits = {d["worker_id"]: t for t, kind, d in events if kind == "FOLLOWING_EXIT"}
    # FIFO direction handoff can batch the three initial arrivals before serving reverse.
    assert entries["lead"] < entries["middle"] < entries["last"] < exits["lead"]
    assert entries["opposite"] >= max(exits[k] for k in ("lead", "middle", "last"))
    assert not traffic.following.edges["AM"].occupants
    assert any(kind == "FOLLOWING_HOLD" and d["reason"] == "junction" for _, kind, d in events)
    assert any(kind == "FOLLOWING_HOLD" and d["reason"] == "direction" for _, kind, d in events)
    assert any(kind == "FOLLOWING_SLOWDOWN" for _, kind, _ in events)
    for name in ("lead", "middle", "last"):
        start = next(t for t, kind, d in events if kind == "TRAFFIC_CONTROL_STOP_BEGIN" and d["worker_id"] == name)
        stop = next(t for t, kind, d in events if kind == "TRAFFIC_CONTROL_STOP_COMPLETE" and d["worker_id"] == name)
        assert (stop - start) * 60 == pytest.approx(4)
    grants = [(t, d) for t, kind, d in events if kind == "EDGE_ENTER" and d.get("motion")]
    assert all(d["motion"]["peak"] <= 2 * 5280/3600+1e-7 for _, d in grants if d["edge_id"] == "MB")
    assert max(d["motion"]["to"]["x"] for t, d in grants if t < 70/60 and d["worker_id"] == "lead") <= 170
    def x_at(name, time):
        _, latest = next((t,d) for t,d in reversed(grants) if t <= time and d["worker_id"] == name)
        m = latest["motion"]
        progress = motion_progress(m["distance_ft"], m["accel"], m["decel"], m["peak"],
                                   (time-latest["start_min"])*60)/m["distance_ft"]
        return m["from"]["x"] + progress*(m["to"]["x"]-m["from"]["x"])
    for leader, follower, reach in [("lead", "middle", 9), ("middle", "last", 9)]:
        for i in range(1001):
            t = entries[follower] + (exits[leader]-entries[follower])*i/1000
            assert x_at(leader, t)-x_at(follower, t)-reach >= TEST_PROFILE["minimum_clearance_ft"]-1e-6
    assert min(traffic.following.minimum_gap.values()) >= TEST_PROFILE["minimum_clearance_ft"]


def test_incomplete_resource_profile_falls_back_to_exclusive():
    _, traffic, _ = make_traffic(missing=True)
    assert not traffic.following.edges
    assert traffic.net.edges["AM"].occupancy["enforced"] == EXCLUSIVE
    assert traffic.net.edges["AM"].occupancy["activation_rejection"]


def test_short_routing_split_uses_the_whole_straight_corridor():
    _, traffic, _ = make_traffic()
    network = traffic.net
    network.nodes["M"].x = 5
    for edge in network.edges.values():
        edge.distance_ft = abs(network.nodes[edge.a].x-network.nodes[edge.b].x)
    reconstructed = TrafficManager(Environment(), network, traffic.cfg)
    assert reconstructed.following.edges["AM"] is reconstructed.following.edges["MB"]
    assert reconstructed.following.edges["AM"].length == 180
    assert network.edges["AM"].occupancy["enforced"] == FOLLOWING


def test_inbound_forklift_reserves_aisle_before_blocking_its_exit():
    _, baseline, _ = make_traffic(stop=False)
    net = baseline.net
    group = "AISLE::PA::W::A11"
    for eid in ("BE", "EB"):
        edge = net.edges[eid]
        edge.control_group = group
        edge.control_capacity = 1
    runtime = ConcurrentWarehouseRuntime({})
    runtime.network = net
    runtime.traffic = TrafficManager(runtime.env, net, baseline.cfg, runtime.emit)
    inbound = WorkerState("inbound", "forklift", "W")
    outbound = WorkerState("outbound", "forklift", "E")
    finished = []

    def exit_aisle():
        req, _ = yield from runtime.traffic.acquire_control(outbound, group)
        runtime.worker_control[outbound.id] = {"group": group, "req": req}
        yield runtime.env.timeout(4 / 60)
        yield from runtime._travel(outbound, "W", "forklift", loaded=True)
        finished.append(outbound.id)

    def enter_aisle():
        yield runtime.env.timeout(1 / 60)
        yield from runtime._travel(inbound, "E", "forklift")
        finished.append(inbound.id)

    runtime.env.process(exit_aisle())
    runtime.env.process(enter_aisle())
    runtime.env.run(max_events=10000)
    assert finished == ["outbound", "inbound"]
    assert runtime.traffic.control_owner == {group: inbound.id}
    assert not runtime.traffic.staged_aisles
    assert not runtime.traffic.following.directions["main"].members
    wait = next(event for event in runtime.log if event["event"] == "AISLE_WAIT_BEGIN")
    assert wait["entry_node"] == "W"
    assert wait["current_owner"] == outbound.id
    assert [(event["event"], event["worker_id"]) for event in runtime.log
            if event["event"] in {"CONTROL_AISLE_ENTER", "CONTROL_AISLE_EXIT"}] == [
        ("CONTROL_AISLE_ENTER", outbound.id), ("CONTROL_AISLE_EXIT", outbound.id),
        ("CONTROL_AISLE_ENTER", inbound.id),
    ]


def test_dedicated_approach_waits_outside_the_aisle_until_the_owner_exits():
    positions = {"K":0, "H":30, "M":50, "P":100, "Q":125}
    group = "AISLE::PA::P::A07"
    edges = [{"id":a+b, "a":a, "b":b, "distance_ft":positions[b]-positions[a], "width_ft":5,
              "bidirectional":False, "allowed_modes":["forklift"],
              "aisle_approach":"Aisle 7 entry" if a == "H" else None,
              "control_group":group if a == "M" else None}
             for a,b in [("K","H"),("H","M"),("M","P"),("P","Q")]]
    network = load_network({"nodes":[dict(id=k,x=v) for k,v in positions.items()], "edges":edges})
    assert network.edges["MP"].control_group == group
    env, events = Environment(), []
    profiles = compile_profiles({"physical_profiles":{"forklift":TEST_PROFILE}})
    traffic = TrafficManager(env, network, {"physical_profiles":profiles},
                             lambda event, **data: events.append((env.now, event, data)))
    assert traffic.aisle_approaches["HM"]["node"] == "H"
    lead, follow = SimpleNamespace(id="lead"), SimpleNamespace(id="follow")

    def lead_job():
        lease, _ = yield from traffic.acquire_control(lead, group)
        yield env.timeout(20/60)  # Picking dwell with the aisle lease.
        yield from traffic.edge(lead, "PQ", "forklift", 5, "P", "Q", loaded=True)
        yield from traffic.release_control(lead, group, lease)

    def following_job():
        yield from traffic.edge(follow, "KH", "forklift", 5, "K", "H", next_eid="HM", loaded=False)
        yield from traffic.edge(follow, "HM", "forklift", 5, "H", "M", next_eid="MP", loaded=False)
        lease, _ = yield from traffic.acquire_control(follow, group, entry_node="M", entry_edge="MP")
        yield from traffic.edge(follow, "MP", "forklift", 5, "M", "P", loaded=False)
        yield from traffic.edge(follow, "PQ", "forklift", 5, "P", "Q", loaded=True)
        yield from traffic.release_control(follow, group, lease)

    env.process(lead_job())
    env.process(following_job())
    env.run(max_events=10000)
    wait_at, _, wait = next(entry for entry in events if entry[1] == "AISLE_WAIT_BEGIN")
    assert (wait["entry_node"], wait["holding_path"], wait["current_owner"]) == ("H", "Aisle 7 entry", "lead")
    assert wait["aisle_name"] == "Picking aisle 7"
    released = next(t for t,event,d in events if event == "CONTROL_AISLE_EXIT" and d["worker_id"] == "lead")
    crosses_mouth = next(t for t,event,d in events if event == "EDGE_ENTER" and d["edge_id"] == "HM")
    assert wait_at < released <= crosses_mouth
    assert max(d["occupancy"] for _,event,d in events if event == "CONTROL_AISLE_ENTER") == 1
    assert not traffic.staged_junctions and not traffic.staged_aisles
    assert traffic.gr[group].users == 0
    network.edges["HM"].bidirectional = True
    invalid = TrafficManager(Environment(), network, {"physical_profiles":profiles})
    assert "HM" not in invalid.aisle_approaches
    assert "one-way" in invalid.aisle_approach_errors["HM"]["reason"]
