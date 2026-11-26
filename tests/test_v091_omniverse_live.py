from pathlib import Path
from fastapi.testclient import TestClient
from studio.app import app
from warehouse_des.physical import WarehouseNetwork, CalibratedWarehouseGeometry
from warehouse_des.omniverse import export_usda

client=TestClient(app)

def scenario():
    return {
        "name":"Omniverse Live",
        "seed":42,
        "resources":{"picker":{"capacity":2},"pick_cart":{"capacity":2}},
        "demand":{"orders":3,"release_window_minutes":1,"stops":["W060508","W073706"],"stops_per_order":1},
        "release":{"mode":"continuous","wave_interval_minutes":120,"first_wave_minute":0},
        "task_generation":{"mode":"discrete_order","batch_size":2},
        "dispatch":{"mode":"nearest"},
        "picking":{"start_location":"DISPATCH","return_to":"STAGE","pick_seconds_per_stop":12},
        "travel":{"picker_speed_ft_per_sec":4.0,"default_leg_ft":140},
        "physical_network":"reference","physical_mode":"strict",
        "traffic":{"dynamic_routing":False,"within_capacity_slowdown":.12},
        "cost":{"picker_labor_per_hour":28,"pick_cart_per_hour":2,"travel_energy_per_hour":0},
    }

def test_omniverse_state_tracks_active_session():
    r=client.post('/api/live/start',json={"scenario":scenario()})
    assert r.status_code==200, r.text
    sid=r.json()['session_id']
    state=client.get('/api/omniverse/state')
    assert state.status_code==200, state.text
    body=state.json()
    assert body['session_id']==sid
    assert len(body['workers'])==2
    assert {'x','y','status','route','tour_route'} <= set(body['workers'][0])
    client.post('/api/live/stop',json={'session_id':sid})

def test_latest_is_read_only_snapshot():
    r=client.post('/api/live/start',json={"scenario":scenario()})
    sid=r.json()['session_id']
    a=client.get('/api/live/latest').json()['snapshot']
    b=client.get('/api/live/latest').json()['snapshot']
    assert a['time_min']==b['time_min']
    client.post('/api/live/stop',json={'session_id':sid})

def test_export_has_live_scopes(tmp_path):
    layout={"fidelity":"CALIBRATED_SCHEMATIC","bounds":{"min_x":0,"max_x":100,"min_y":0,"max_y":100},"zones":[],"rack_blocks":[],"service_areas":[]}
    text=export_usda(layout,tmp_path/'x.usda').read_text()
    assert 'def Scope "Actors"' in text
    assert 'def Scope "Routes"' in text

def test_adapter_script_packaged():
    p=Path(__file__).resolve().parents[1]/'omniverse_live_adapter.py'
    text=p.read_text()
    assert '/api/omniverse/state' in text
    assert '/Warehouse/Actors' in text
