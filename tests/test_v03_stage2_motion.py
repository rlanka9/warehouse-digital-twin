from warehouse_des.runtime.motion import MotionProfile, run_seconds, edge_motion_seconds, forklift_vertical_seconds
from warehouse_des.physical.network import WarehouseNetwork


def test_trapezoidal_profile_is_slower_than_cruise_only_for_short_run():
    t=run_seconds(20,6,2,2.5)
    assert t > 20/6
    assert t < 20


def test_straight_micro_edges_are_one_motion_run():
    net=WarehouseNetwork.from_dict({
        'nodes':[{'id':'A','x':0,'y':0},{'id':'B','x':4,'y':0},{'id':'C','x':8,'y':0},{'id':'D','x':12,'y':0}],
        'edges':[
            {'id':'e1','a':'A','b':'B','distance_ft':4,'bidirectional':False},
            {'id':'e2','a':'B','b':'C','distance_ft':4,'bidirectional':False},
            {'id':'e3','a':'C','b':'D','distance_ft':4,'bidirectional':False},
        ]})
    secs,runs=edge_motion_seconds(net,['A','B','C','D'],['e1','e2','e3'],MotionProfile(6,2,2.5,2.5,35))
    assert len(runs)==1
    assert abs(sum(secs)-runs[0]['seconds']) < 1e-9


def test_turn_splits_motion_run():
    net=WarehouseNetwork.from_dict({
        'nodes':[{'id':'A','x':0,'y':0},{'id':'B','x':10,'y':0},{'id':'C','x':10,'y':10}],
        'edges':[{'id':'e1','a':'A','b':'B','distance_ft':10,'bidirectional':False},{'id':'e2','a':'B','b':'C','distance_ft':10,'bidirectional':False}]})
    _,runs=edge_motion_seconds(net,['A','B','C'],['e1','e2'],MotionProfile(6,2,2.5,2.0,35))
    assert len(runs)==2
    assert runs[0]['end_speed_ft_s']==2.0
    assert runs[1]['start_speed_ft_s']==2.0


def test_vertical_mast_time_increases_by_level():
    c={'level_height_ft':3,'lift_speed_ft_s':1,'lower_speed_ft_s':1.5,'fork_cycle_seconds':5}
    low,_=forklift_vertical_seconds(0,c)
    high,meta=forklift_vertical_seconds(3,c)
    assert high > low
    assert meta['height_ft']==9
