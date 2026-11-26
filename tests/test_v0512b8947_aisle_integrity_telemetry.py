from types import SimpleNamespace
from studio.app import _aisle_integrity_from_events


def fake_rt(capacity=1):
    return SimpleNamespace(traffic=SimpleNamespace(gr={"AISLE::PA::P::A05": SimpleNamespace(capacity=capacity)}))


def test_independent_aisle_replay_passes_when_second_forklift_waits_until_exit():
    events=[
        {"time_min":1.0,"event":"CONTROL_AISLE_REQUEST","worker_id":"F1","control_group":"AISLE::PA::P::A05"},
        {"time_min":1.0,"event":"CONTROL_AISLE_ENTER","worker_id":"F1","control_group":"AISLE::PA::P::A05"},
        {"time_min":1.1,"event":"CONTROL_AISLE_REQUEST","worker_id":"F2","control_group":"AISLE::PA::P::A05"},
        {"time_min":1.1,"event":"CONTROL_AISLE_WAIT","worker_id":"F2","control_group":"AISLE::PA::P::A05","wait_min":0.9},
        {"time_min":2.0,"event":"CONTROL_AISLE_EXIT","worker_id":"F1","control_group":"AISLE::PA::P::A05"},
        {"time_min":2.0,"event":"CONTROL_AISLE_ENTER","worker_id":"F2","control_group":"AISLE::PA::P::A05"},
        {"time_min":2.5,"event":"CONTROL_AISLE_EXIT","worker_id":"F2","control_group":"AISLE::PA::P::A05"},
    ]
    a=_aisle_integrity_from_events(fake_rt(),events,8.0)
    assert a["status"]=="PASS"
    assert a["max_simultaneous_occupancy"]==1
    assert a["occupancy_violations"]==0
    assert a["lock_waits"]==1
    assert a["total_aisle_wait_min"]==0.9
    assert a["aisle_entries"]==2


def test_independent_aisle_replay_detects_overlap_even_if_runtime_claimed_it_was_ok():
    events=[
        {"time_min":1.0,"event":"CONTROL_AISLE_ENTER","worker_id":"F1","control_group":"AISLE::PA::P::A05"},
        {"time_min":1.2,"event":"CONTROL_AISLE_ENTER","worker_id":"F2","control_group":"AISLE::PA::P::A05"},
        {"time_min":1.8,"event":"CONTROL_AISLE_EXIT","worker_id":"F1","control_group":"AISLE::PA::P::A05"},
        {"time_min":2.0,"event":"CONTROL_AISLE_EXIT","worker_id":"F2","control_group":"AISLE::PA::P::A05"},
    ]
    a=_aisle_integrity_from_events(fake_rt(),events,8.0)
    assert a["status"]=="FAIL"
    assert a["max_simultaneous_occupancy"]==2
    assert a["occupancy_violations"]==1
    assert a["violations"][0]["workers"]==["F1","F2"]


def test_zero_entries_is_not_a_false_pass():
    a=_aisle_integrity_from_events(fake_rt(),[],8.0)
    assert a["status"]=="NOT_EXERCISED"


def test_analytics_and_runs_show_integrity_stats():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    analytics=(root/'studio/static/simulation_analytics.html').read_text(encoding='utf-8')
    runs=(root/'studio/static/simulation_runs.html').read_text(encoding='utf-8')
    assert 'Aisle Constraint Integrity' in analytics
    assert 'SINGLE-FORKLIFT AISLE CONSTRAINT VALIDATED' in analytics
    assert 'Max simultaneous occupancy' in analytics
    assert 'Aisle violations' in runs
