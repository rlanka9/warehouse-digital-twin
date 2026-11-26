from types import SimpleNamespace

from warehouse_des.core import Environment
from warehouse_des.designer import designer_graph_to_physical
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.physical.traffic import TrafficManager


def test_physical_aisle_id_drives_control_membership_even_outside_control_geometry():
    graph={
        'nodes':[
            {'id':'A','type':'intersection','x_ft':0,'y_ft':0},
            {'id':'B','type':'intersection','x_ft':100,'y_ft':0},
            {'id':'C','type':'rack_access','x_ft':100,'y_ft':5},
        ],
        'edges':[
            {'id':'E1','from':'A','to':'B','length_ft':100,'modes':['forklift'],'physical_aisle_id':'PA::01'},
            {'id':'E2','from':'B','to':'C','length_ft':5,'modes':['forklift'],'physical_aisle_id':'PA::01'},
        ],
        # Deliberately tiny / misplaced geometry: semantic ID must still bind both edges.
        'traffic_controls':[
            {'id':'CTRL::01','enabled':True,'mode':'forklift','capacity':1,'physical_aisle_id':'PA::01',
             'x_ft':999,'y_ft':999,'width_ft':1,'height_ft':1,'edge_ids':[]}
        ],
    }
    physical=designer_graph_to_physical(graph,'WH')
    assert {e['control_group'] for e in physical['edges']} == {'AISLE::PA::01'}
    assert {e['physical_aisle_id'] for e in physical['edges']} == {'PA::01'}


def test_capacity_one_control_never_allows_two_forklifts_inside_same_aisle():
    physical={
        'nodes':[{'id':'A'},{'id':'B'}],
        'edges':[{'id':'E1','a':'A','b':'B','distance_ft':10,'capacity':2,'bidirectional':False,
                  'allowed_modes':['forklift'],'control_group':'CTRL::01','control_capacity':1,
                  'physical_aisle_id':'PA::01'}],
    }
    net=WarehouseNetwork.from_dict(physical)
    env=Environment(); events=[]
    tm=TrafficManager(env,net,emit=lambda event,**kw: events.append((round(env.now,6),event,kw)))

    def occupy(worker, hold_min):
        req, _ = yield from tm.acquire_control(worker,'CTRL::01')
        yield env.timeout(hold_min)
        yield from tm.release_control(worker,'CTRL::01',req)

    env.process(occupy(SimpleNamespace(id='FORKLIFT-001'),1.0))
    env.process(occupy(SimpleNamespace(id='FORKLIFT-002'),1.0))
    env.run()

    enters=[x for x in events if x[1]=='CONTROL_AISLE_ENTER']
    exits=[x for x in events if x[1]=='CONTROL_AISLE_EXIT']
    waits=[x for x in events if x[1]=='CONTROL_AISLE_WAIT']
    assert len(enters)==2 and len(exits)==2
    assert enters[0][0] == 0.0
    assert exits[0][0] == 1.0
    assert enters[1][0] >= exits[0][0]
    assert waits and waits[0][2]['wait_min'] >= 1.0
    assert all(x[2]['occupancy'] == 1 for x in enters)
