from fastapi.testclient import TestClient
from studio.app import app

client=TestClient(app)

def scenario():
    return {
        "name":"Live Reference",
        "seed":42,
        "resources":{"picker":{"capacity":2},"pick_cart":{"capacity":2}},
        "demand":{"orders":5,"release_window_minutes":2,"stops":["W060508","W073706"],"stops_per_order":1},
        "release":{"mode":"continuous","wave_interval_minutes":120,"first_wave_minute":0},
        "task_generation":{"mode":"discrete_order","batch_size":2},
        "dispatch":{"mode":"nearest"},
        "picking":{"start_location":"DISPATCH","return_to":"STAGE","pick_seconds_per_stop":12},
        "travel":{"picker_speed_ft_per_sec":4.0,"default_leg_ft":140},
        "physical_network":"reference","physical_mode":"strict",
        "traffic":{"dynamic_routing":False,"within_capacity_slowdown":.12},
        "cost":{"picker_labor_per_hour":28,"pick_cart_per_hour":2,"travel_energy_per_hour":0},
    }

def test_live_ui_present():
    html=client.get('/').text
    assert 'LIVE SIMULATION' in html
    assert 'Start / Reset' in html
    assert 'Step Event' in html

def test_live_session_start_advance_step():
    r=client.post('/api/live/start',json={"scenario":scenario()})
    assert r.status_code==200, r.text
    body=r.json(); sid=body['session_id']; snap=body['snapshot']
    assert snap['orders']==5
    assert len(snap['workers'])==2
    a=client.post('/api/live/advance',json={"session_id":sid,"delta_minutes":1.0,"max_events":50000})
    assert a.status_code==200, a.text
    assert a.json()['snapshot']['time_min']>=1.0
    st=client.post('/api/live/step',json={"session_id":sid})
    assert st.status_code==200, st.text
    stop=client.post('/api/live/stop',json={"session_id":sid})
    assert stop.status_code==200


def test_playback_buffer_does_not_authorize_unprocessed_time():
    start = client.post("/api/live/start", json={"scenario": scenario()}).json()
    sid, cursor = start["session_id"], start["event_cursor"]
    try:
        limited = client.post("/api/live/advance", json={
            "session_id": sid, "delta_minutes": 1, "max_events": 1,
        }).json()
        assert limited["buffered_until_min"] < 1
        caught_up = client.post("/api/live/advance", json={
            "session_id": sid, "target_min": 1, "after_event_cursor": cursor, "max_events": 50000,
        }).json()
        assert caught_up["buffered_until_min"] == 1
        assert len(caught_up["events"]) == caught_up["event_cursor"] - cursor
        retry = client.post("/api/live/advance", json={
            "session_id": sid, "target_min": 1, "after_event_cursor": cursor, "max_events": 50000,
        }).json()
        assert retry["events"] == caught_up["events"]
        assert retry["buffered_until_min"] == 1
        reference = client.post("/api/live/start", json={"scenario": scenario()}).json()
        try:
            single = client.post("/api/live/advance", json={
                "session_id": reference["session_id"], "delta_minutes": 1, "max_events": 50000,
            }).json()
            assert single["events"] == caught_up["events"]
            assert single["snapshot"]["orchestrator"] == caught_up["snapshot"]["orchestrator"]
        finally:
            client.post("/api/live/stop", json={"session_id": reference["session_id"]})
    finally:
        client.post("/api/live/stop", json={"session_id": sid})
