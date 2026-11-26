import json
import pytest
from fastapi.testclient import TestClient
from studio.app import app
from warehouse_des.physical import adapt_graph_dict, WarehouseNetwork
from warehouse_des.runtime import WarehouseOrder, ConcurrentWarehouseRuntime

client=TestClient(app)

def canonical():
    return {"nodes":[
      {"id":"DISPATCH"},{"id":"BIN::PA2::400::A001"},{"id":"BIN::PA2::400::B001"},{"id":"STAGE"}],
      "edges":[
      {"id":"e1","a":"DISPATCH","b":"BIN::PA2::400::A001","distance_ft":50,"capacity":2},
      {"id":"e2","a":"DISPATCH","b":"BIN::PA2::400::B001","distance_ft":200,"capacity":2},
      {"id":"e3","a":"BIN::PA2::400::A001","b":"STAGE","distance_ft":50,"capacity":2},
      {"id":"e4","a":"BIN::PA2::400::B001","b":"STAGE","distance_ft":200,"capacity":2}]}

def cfg():
    return {"name":"PA2 strict test","warehouse":"PA2","physical_mode":"strict","physical_network":canonical(),
      "resources":{"picker":{"capacity":1}},"release":{"mode":"wave","wave_interval_minutes":60,"first_wave_minute":0},
      "task_generation":{"mode":"discrete_order"},"dispatch":{"mode":"nearest"},
      "picking":{"start_location":"DISPATCH","return_to":"STAGE","pick_seconds_per_stop":1},
      "travel":{"picker_speed_ft_per_sec":4},"traffic":{},"cost":{}}

def test_health_061():
    assert client.get('/api/health').json()['version']=='0.9.0'

def test_networkx_links_adapter():
    raw={"nodes":[{"id":"DISPATCH"},{"id":"BIN::PA2::400::A001"}],"links":[{"source":"DISPATCH","target":"BIN::PA2::400::A001","weight":123}]}
    out=adapt_graph_dict(raw,"PA2")
    assert out['edges'][0]['distance_ft']==123

def test_sap_bin_alias_resolution():
    net=WarehouseNetwork.from_dict(adapt_graph_dict(canonical(),"PA2"))
    assert net.resolve_location('A001')=='BIN::PA2::400::A001'
    assert net.distance('DISPATCH','A001')==50

def test_strict_rejects_missing_location():
    rt=ConcurrentWarehouseRuntime(cfg())
    with pytest.raises(ValueError,match='Strict physical validation failed'):
        rt.run([WarehouseOrder('O1',0,['MISSING_BIN'])])

def test_graph_nearest_dispatch_beats_input_order():
    rt=ConcurrentWarehouseRuntime(cfg())
    rt.run([WarehouseOrder('FAR',0,['B001']),WarehouseOrder('NEAR',0,['A001'])])
    assigned=[e for e in rt.log if e['event']=='TASK_ASSIGNED']
    assert assigned[0]['order_ids']==['NEAR']

def test_reference_runtime_strict_api():
    scenario={"name":"ref","warehouse":"PA2","physical_mode":"strict","physical_network":"reference",
      "resources":{"picker":{"capacity":2},"pick_cart":{"capacity":2}},
      "release":{"mode":"wave","wave_interval_minutes":60,"first_wave_minute":0},
      "task_generation":{"mode":"discrete_order"},"dispatch":{"mode":"nearest"},
      "picking":{"start_location":"DISPATCH","return_to":"STAGE","pick_seconds_per_stop":1},
      "travel":{"picker_speed_ft_per_sec":4},"traffic":{},"cost":{},
      "demand":{"orders":4,"release_window_minutes":0,"stops_per_order":1,"candidate_stops":["W060508","W073706"]}}
    r=client.post('/api/runtime/run',json={"scenario":scenario})
    assert r.status_code==200, r.text
    x=r.json(); assert x['physical_mode']=='strict' and x['physical_nodes']>0 and x['orders_completed']==4

def test_tuple_edge_adapter():
    raw={"nodes":["A","B"],"edges":[["A","B",77]]}
    out=adapt_graph_dict(raw,"PA2")
    assert out["edges"][0]["distance_ft"]==77

def test_networkx_adjacency_adapter():
    raw={"nodes":[{"id":"A"},{"id":"B"}],"adjacency":[[{"id":"B","weight":55}],[{"id":"A","weight":55}]]}
    out=adapt_graph_dict(raw,"PA2")
    assert len(out["edges"])==1 and out["edges"][0]["distance_ft"]==55
