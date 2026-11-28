from warehouse_des.core import Environment
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.physical.traffic import TrafficManager

class W:
    def __init__(self,id): self.id=id

def test_segment_wait_begin_reports_exact_current_owner():
    net=WarehouseNetwork.from_dict({
        'nodes':[{'id':'A','x':0,'y':0},{'id':'B','x':10,'y':0}],
        'edges':[
            {'id':'E_AB','a':'A','b':'B','distance_ft':10,'capacity':2,'bidirectional':False},
            {'id':'E_BA','a':'B','b':'A','distance_ft':10,'capacity':2,'bidirectional':False},
        ]})
    env=Environment(); events=[]
    tm=TrafficManager(env,net,emit=lambda ev,**kw: events.append((env.now,ev,kw)))
    def move(w,eid,a,b):
        yield from tm.edge(w,eid,'forklift',10,a,b,duration_sec=60)
    env.process(move(W('FORKLIFT-001'),'E_AB','A','B'))
    env.process(move(W('FORKLIFT-002'),'E_BA','B','A'))
    env.run()
    wait=next(x for x in events if x[1]=='SEGMENT_WAIT_BEGIN' and x[2]['worker_id']=='FORKLIFT-002')
    assert wait[2]['segment_id']=='SEG::A::B'
    assert wait[2]['current_owner']=='FORKLIFT-001'


def test_junction_wait_begin_reports_exact_current_owner():
    net=WarehouseNetwork.from_dict({
        'nodes':[{'id':'A','x':0,'y':0},{'id':'B','x':0,'y':10},{'id':'J','x':10,'y':5},{'id':'C','x':20,'y':5}],
        'edges':[
            {'id':'AJ','a':'A','b':'J','distance_ft':10,'capacity':2,'bidirectional':False},
            {'id':'BJ','a':'B','b':'J','distance_ft':10,'capacity':2,'bidirectional':False},
            {'id':'JC','a':'J','b':'C','distance_ft':10,'capacity':2,'bidirectional':False},
        ]})
    env=Environment(); events=[]
    tm=TrafficManager(env,net,emit=lambda ev,**kw: events.append((env.now,ev,kw)))
    def move(w,eid,a):
        yield from tm.edge(w,eid,'forklift',10,a,'J',duration_sec=60)
    env.process(move(W('FORKLIFT-003'),'AJ','A'))
    env.process(move(W('FORKLIFT-002'),'BJ','B'))
    env.run()
    wait=next(x for x in events if x[1]=='JUNCTION_WAIT_BEGIN' and x[2]['worker_id']=='FORKLIFT-002')
    assert wait[2]['node_id']=='J'
    assert wait[2]['current_owner']=='FORKLIFT-003'


def test_live_ui_displays_traffic_resource_owner_and_wait_details():
    html=open('studio/static/network_simulation.html',encoding='utf-8').read()
    assert "trafficWait={type:'SEGMENT'" in html
    assert "trafficWait={type:'JUNCTION'" in html
    assert "Owned by:" in html
    assert "Queue position:" in html
    assert "Waiting for: <strong>${safe(sw.trafficWait.type)}" in html

def test_segment_owner_handoff_is_visible_without_unknown_gap():
    net=WarehouseNetwork.from_dict({
        'nodes':[{'id':'A','x':0,'y':0},{'id':'B','x':10,'y':0}],
        'edges':[{'id':'E','a':'A','b':'B','distance_ft':10,'capacity':3,'bidirectional':False}]})
    env=Environment(); events=[]
    tm=TrafficManager(env,net,emit=lambda ev,**kw: events.append((env.now,ev,kw)))
    def move(w,delay):
        if delay: yield env.timeout(delay)
        yield from tm.edge(w,'E','forklift',10,'A','B',duration_sec=60)
    env.process(move(W('FORKLIFT-001'),0))
    env.process(move(W('FORKLIFT-002'),0))
    # arrives exactly when F1 releases and F2 is granted
    env.process(move(W('FORKLIFT-003'),1.000001))
    env.run()
    wait=next(x for x in events if x[1]=='SEGMENT_WAIT_BEGIN' and x[2]['worker_id']=='FORKLIFT-003')
    assert wait[2]['current_owner']=='FORKLIFT-002'

    wait = next(data for _, event, data in events if event == "SEGMENT_WAIT_BEGIN")
    assert wait["blocking_rule"] == "Exclusive physical segment"
    assert wait["segment_length_ft"] == 10
    assert (wait["from_node"], wait["to_node"]) == ("A", "B")
    releases = [(t, data["worker_id"]) for t, event, data in events if event == "SEGMENT_RELEASED"]
    assert releases == [(1, "FORKLIFT-001"), (2, "FORKLIFT-002"), (3, "FORKLIFT-003")]
