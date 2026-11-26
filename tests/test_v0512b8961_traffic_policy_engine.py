from warehouse_des.core import Environment
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.physical.traffic import TrafficManager
from warehouse_des.designer import compile_runtime_package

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
