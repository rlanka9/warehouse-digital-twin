from warehouse_des.designer import designer_graph_to_physical


def test_legacy_rack_serving_path_becomes_capacity_one_physical_aisle():
    graph={
        'nodes':[
            {'id':'N0','type':'intersection','x_ft':0,'y_ft':0},
            {'id':'N1','type':'intersection','x_ft':0,'y_ft':10},
            {'id':'R1','type':'rack_access','x_ft':1,'y_ft':5},
            {'id':'M0','type':'intersection','x_ft':-10,'y_ft':0},
            {'id':'M1','type':'intersection','x_ft':10,'y_ft':0},
        ],
        'edges':[
            {'id':'A1','from':'N0','to':'N1','path_id':'aisle_path','modes':['forklift'],'length_ft':10,'capacity':1},
            {'id':'A2','from':'N1','to':'N0','path_id':'aisle_path','modes':['forklift'],'length_ft':10,'capacity':1},
            {'id':'SP1','from':'N1','to':'R1','path_id':'aisle_path','access':True,'rack_id':'rack1','modes':['forklift'],'length_ft':1,'capacity':1},
            {'id':'SP2','from':'R1','to':'N1','path_id':'aisle_path','access':True,'rack_id':'rack1','modes':['forklift'],'length_ft':1,'capacity':1},
            {'id':'M','from':'M0','to':'M1','path_id':'main_path','modes':['forklift'],'length_ft':20,'capacity':4},
        ],
        'traffic_controls':[]
    }
    out=designer_graph_to_physical(graph,'WH')
    by={e['id']:e for e in out['edges']}
    for eid in ('A1','A2','SP1','SP2'):
        assert by[eid]['physical_aisle_id'].startswith('CORRIDOR::')
        assert by[eid]['control_group'].startswith('AISLE::CORRIDOR::')
        assert by[eid]['control_capacity']==1
    assert by['M']['physical_aisle_id'] is None
    assert by['M']['control_group'] is None


def test_simulation_playback_uses_actual_edge_timing_not_whole_route_estimate():
    from pathlib import Path
    html=(Path(__file__).resolve().parents[1]/'studio'/'static'/'network_simulation.html').read_text()
    body=html.split('function travelPosition(leg,time){',1)[1].split('\nfunction newResourceStats(',1)[0]
    assert 'The edge grant is authoritative' in body
    assert 'Math.max(0,Math.min(1' in body
    assert 'estimated_end_min' not in body
    assert 'leg.a.x+(leg.b.x-leg.a.x)*q' in body
