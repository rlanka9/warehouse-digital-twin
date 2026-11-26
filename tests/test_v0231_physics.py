from warehouse_sim.routing.pa2_schematic import PA2SchematicRouter
from warehouse_sim.domain.models import PickTask, PickingResource
from warehouse_sim.runtime.simulation import PythonWarehouseSimulation

def test_route_enters_aisle_to_bin_depth():
    r=PA2SchematicRouter(); p=r.route_to_entry('PICKERS','W074505'); inside=r.route_entry_to_bin('W074505')
    assert p[-1]==inside[0]
    assert inside[0][0]==inside[-1][0]
    assert inside[0][1] != inside[-1][1]
    assert r.validate_route('PICKERS','W074505')

def test_des_locks_aisle_before_inside_travel_and_speed_is_physical():
    router=PA2SchematicRouter(); rs=[PickingResource('P01','FL01',base_speed_ft_s=4,efficiency=1),PickingResource('P02','FL02',base_speed_ft_s=4,efficiency=1)]
    tasks=[PickTask('T1','D1','W074505','W07',release_time=0),PickTask('T2','D2','W071205','W07',release_time=0)]
    sim=PythonWarehouseSimulation(rs,router); sim.run(tasks); ev=sim.events.rows()
    # every aisle enter precedes the travel whose destination is the actual bin
    for tid in ('T1','T2'):
        a=next(i for i,e in enumerate(ev) if e['task_id']==tid and e['event_type']=='AISLE_ENTER')
        b=next(i for i,e in enumerate(ev) if i>a and e['task_id']==tid and e['event_type']=='TRAVEL_START' and e['details']['to'].startswith('W07'))
        assert a < b
        assert abs(ev[b]['details']['speed_ft_s']-4.0)<1e-9
    waits=[e['details']['wait_min'] for e in ev if e['event_type']=='AISLE_ENTER' and e['location']=='W07']
    assert max(waits)>0
