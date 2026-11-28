from types import SimpleNamespace
from pathlib import Path

from warehouse_des.core import Environment
from warehouse_des.designer import designer_graph_to_physical
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.physical.traffic import TrafficManager


def test_physical_rack_aisle_is_forced_to_single_forklift_even_if_saved_capacity_is_higher():
    graph={
        'nodes':[
            {'id':'MOUTH','type':'intersection','x_ft':0,'y_ft':0},
            {'id':'A1','type':'intersection','x_ft':0,'y_ft':20},
            {'id':'BIN','type':'rack_access','x_ft':2,'y_ft':20},
        ],
        'edges':[
            {'id':'AISLE','from':'MOUTH','to':'A1','length_ft':20,'modes':['forklift'],'physical_aisle_id':'PA::P::A08','control_capacity':4},
            {'id':'SPUR','from':'A1','to':'BIN','length_ft':2,'modes':['forklift'],'physical_aisle_id':'PA::P::A08','access':True,'rack_id':'R1','control_capacity':4},
        ],
        'traffic_controls':[{'id':'C','enabled':True,'physical_aisle_id':'PA::P::A08','capacity':3,'edge_ids':['AISLE','SPUR']}]
    }
    p=designer_graph_to_physical(graph,'PA2')
    assert {e['control_group'] for e in p['edges']} == {'AISLE::PA::P::A08'}
    assert {e['control_capacity'] for e in p['edges']} == {1}


def test_second_forklift_waits_at_entrance_until_first_exits_fifo():
    physical={
        'nodes':[
            {'id':'MOUTH','x':0,'y':0},
            {'id':'INSIDE','x':0,'y':10},
        ],
        'edges':[{'id':'E','a':'MOUTH','b':'INSIDE','distance_ft':10,'capacity':2,'bidirectional':False,
                  'allowed_modes':['forklift'],'control_group':'AISLE::PA::P::A08','control_capacity':1,
                  'physical_aisle_id':'PA::P::A08'}],
    }
    net=WarehouseNetwork.from_dict(physical)
    env=Environment(); events=[]
    tm=TrafficManager(env,net,emit=lambda event,**kw: events.append((round(env.now,6),event,kw)))

    def first():
        w=SimpleNamespace(id='F1')
        req,_=yield from tm.acquire_control(w,'AISLE::PA::P::A08',entry_node='MOUTH',entry_edge='E')
        yield env.timeout(1.0)
        yield from tm.release_control(w,'AISLE::PA::P::A08',req)

    def second():
        yield env.timeout(.1)
        w=SimpleNamespace(id='F2')
        req,_=yield from tm.acquire_control(w,'AISLE::PA::P::A08',entry_node='MOUTH',entry_edge='E')
        # The grant itself is the permission to cross the mouth.
        yield from tm.release_control(w,'AISLE::PA::P::A08',req)

    env.process(first()); env.process(second()); env.run()

    wait_begin=next(x for x in events if x[1]=='AISLE_WAIT_BEGIN' and x[2]['worker_id']=='F2')
    grant=next(x for x in events if x[1]=='AISLE_GRANTED' and x[2]['worker_id']=='F2')
    exit1=next(x for x in events if x[1]=='CONTROL_AISLE_EXIT' and x[2]['worker_id']=='F1')
    assert wait_begin[0] == .1
    assert wait_begin[2]['entry_node'] == 'MOUTH'
    assert wait_begin[2]['current_owner'] == 'F1'
    assert grant[0] >= exit1[0] == 1.0
    assert grant[2]['wait_min'] >= .9


def test_live_ui_pins_waiting_worker_to_aisle_mouth_and_runtime_guards_entry():
    root=Path(__file__).resolve().parents[1]
    html=(root/'studio/static/network_simulation.html').read_text()
    runtime=(root/'warehouse_des/runtime/runtime.py').read_text()
    assert "AISLE_WAIT_BEGIN" in html
    assert "const held=waitingNode?nodeMap.get(waitingNode):null" in html
    assert "WAITING FOR AISLE" in html
    assert "AISLE_ENTRY_WITHOUT_LOCK" in runtime
    assert "entry_node=nodes[i]" in runtime
