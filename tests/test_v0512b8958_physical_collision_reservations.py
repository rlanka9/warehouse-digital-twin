from warehouse_des.core import Environment
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.physical.traffic import TrafficManager

class W:
    def __init__(self,id): self.id=id

def _network_opposite_edges():
    return WarehouseNetwork.from_dict({
        'nodes':[{'id':'A','x':0,'y':0},{'id':'B','x':10,'y':0}],
        'edges':[
            {'id':'E_AB','a':'A','b':'B','distance_ft':10,'capacity':2,'bidirectional':False},
            {'id':'E_BA','a':'B','b':'A','distance_ft':10,'capacity':2,'bidirectional':False},
        ]})

def test_opposite_directed_edges_share_one_physical_segment_lock():
    env=Environment(); events=[]
    tm=TrafficManager(env,_network_opposite_edges(),emit=lambda ev,**kw: events.append((env.now,ev,kw)))
    def move(w,eid,a,b):
        yield from tm.edge(w,eid,'forklift',10,a,b,duration_sec=60)
    env.process(move(W('F1'),'E_AB','A','B'))
    env.process(move(W('F2'),'E_BA','B','A'))
    env.run()
    enters=[x for x in events if x[1]=='EDGE_ENTER']
    assert len(enters)==2
    # F2 cannot enter until F1 has completed the same physical segment.
    assert enters[1][0] >= 1.0
    assert any(x[1]=='SEGMENT_WAIT_BEGIN' and x[2]['worker_id']=='F2' for x in events)
    assert any(x[1]=='SEGMENT_WAIT' and x[2]['worker_id']=='F2' for x in events)

def test_two_incoming_forklifts_cannot_enter_same_junction_together():
    net=WarehouseNetwork.from_dict({
        'nodes':[{'id':'A','x':0,'y':0},{'id':'B','x':0,'y':10},{'id':'J','x':10,'y':5},{'id':'C','x':20,'y':5}],
        'edges':[
            {'id':'AJ','a':'A','b':'J','distance_ft':10,'capacity':2,'bidirectional':False},
            {'id':'BJ','a':'B','b':'J','distance_ft':10,'capacity':2,'bidirectional':False},
            {'id':'JC','a':'J','b':'C','distance_ft':10,'capacity':2,'bidirectional':False},
        ]})
    env=Environment(); events=[]
    tm=TrafficManager(env,net,emit=lambda ev,**kw: events.append((env.now,ev,kw)))
    def move(w,eid,a): yield from tm.edge(w,eid,'forklift',10,a,'J',duration_sec=60)
    env.process(move(W('F1'),'AJ','A')); env.process(move(W('F2'),'BJ','B')); env.run()
    enters=[x for x in events if x[1]=='EDGE_ENTER']
    assert enters[1][0] >= 1.0
    assert any(x[1]=='JUNCTION_WAIT_BEGIN' for x in events)

def test_simulation_ui_latches_segment_and_junction_waits():
    html=open('studio/static/network_simulation.html',encoding='utf-8').read()
    assert "SEGMENT_WAIT_BEGIN" in html
    assert "JUNCTION_WAIT_BEGIN" in html
    assert "WAITING FOR TRAFFIC" in html
