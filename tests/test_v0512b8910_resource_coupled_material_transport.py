from types import SimpleNamespace
from pathlib import Path

from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime


def test_forklift_leg_waits_for_and_attaches_to_carrier():
    cfg={
        'seed':1,'physical_mode':'legacy',
        'resources':{'picker':{'capacity':1},'forklift':{'capacity':1}},
        'travel':{'forklift_speed_ft_per_sec':6,'default_leg_ft':60},
        'picking':{'actor_type':'picker','worker_count':1,'start_location':'POOL'},
        'material_flow':{
            'enabled':True,
            'stages':[
                {'step':'packing','node_id':'PACK','name':'Consolidation','role':'consolidation','processing_time_s':0,'input_mode':'forklift','output_mode':'forklift','terminate':False},
                {'step':'loading','node_id':'LOAD','name':'Loading','role':'loading','processing_time_s':0,'input_mode':'forklift','output_mode':'forklift','terminate':True},
            ]
        }
    }
    rt=ConcurrentWarehouseRuntime(cfg)
    rt.prepare([])
    task=SimpleNamespace(id='T-1',order_ids=['O-1'])
    rt.env.process(rt._material_flow_process(task,'DROP'))
    rt.env.run()
    ev=[e for e in rt.log if e.get('material_id')=='LOAD:T-1']
    names=[e['event'] for e in ev]
    assert names.count('MATERIAL_WAIT_FOR_TRANSPORT')==2
    assert names.count('MATERIAL_ATTACH')==2
    assert names.count('MATERIAL_DETACH')==2
    moves=[e for e in ev if e['event']=='MATERIAL_MOVE_BEGIN']
    assert len(moves)==2
    assert all(e.get('resource_carried') is True for e in moves)
    assert all(e.get('carrier_id')=='FORKLIFT-001' for e in moves)
    assert names[-1]=='MATERIAL_COMPLETE' or 'MATERIAL_COMPLETE' in names


def test_material_does_not_move_when_forklift_capacity_is_occupied_until_release():
    cfg={
        'seed':1,'physical_mode':'legacy',
        'resources':{'picker':{'capacity':1},'forklift':{'capacity':1}},
        'travel':{'forklift_speed_ft_per_sec':6,'default_leg_ft':60},
        'picking':{'actor_type':'picker','worker_count':1,'start_location':'POOL'},
        'material_flow':{'enabled':True,'stages':[{'step':'loading','node_id':'LOAD','name':'Loading','role':'loading','processing_time_s':0,'input_mode':'forklift','output_mode':'forklift','terminate':True}]}
    }
    rt=ConcurrentWarehouseRuntime(cfg)
    rt.prepare([])
    forklift=rt.equipment['forklift']

    def blocker():
        req=yield forklift.request()
        yield rt.env.timeout(1.0)
        forklift.release(req)
    rt.env.process(blocker())
    task=SimpleNamespace(id='T-2',order_ids=['O-2'])
    rt.env.process(rt._material_flow_process(task,'DROP'))
    rt.env.run()
    attach=next(e for e in rt.log if e.get('material_id')=='LOAD:T-2' and e['event']=='MATERIAL_ATTACH')
    assert attach['time_min'] >= 1.0


def test_live_ui_positions_carried_material_from_carrier():
    html=Path('studio/static/network_simulation.html').read_text()
    assert 'if(move.carrier_id)' in html
    assert 'stateAt(move.carrier_id,t)' in html
    assert "typ==='TRANSPORT_ASSIGNED'" in html
    assert "typ==='MATERIAL_ATTACH'" in html
