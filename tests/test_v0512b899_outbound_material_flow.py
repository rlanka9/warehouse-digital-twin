from types import SimpleNamespace
from pathlib import Path

from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime


def test_material_flow_runs_after_drop_as_independent_entity():
    cfg={
        'seed':1,'physical_mode':'legacy','resources':{'forklift':{'capacity':1}},
        'travel':{'forklift_speed_ft_per_sec':6},
        'material_flow':{
            'enabled':True,
            'stages':[
                {'step':'packing','node_id':'PACK','name':'Consolidation','role':'consolidation','processing_time_s':10,'input_mode':'forklift','output_mode':'conveyor','terminate':False},
                {'step':'shipping_staging','node_id':'STAGE','name':'Shipping Staging','role':'staging','processing_time_s':5,'input_mode':'conveyor','output_mode':'forklift','terminate':False},
                {'step':'loading','node_id':'LOAD','name':'Loading','role':'loading','processing_time_s':8,'input_mode':'forklift','output_mode':'forklift','terminate':True},
            ]
        }
    }
    rt=ConcurrentWarehouseRuntime(cfg)
    rt.prepare([])
    task=SimpleNamespace(id='T-1', order_ids=['O-1'])
    rt.env.process(rt._material_flow_process(task,'DROP'))
    rt.env.run()
    names=[e['event'] for e in rt.log]
    assert names.count('MATERIAL_STAGE_START')==3
    assert names.count('MATERIAL_STAGE_COMPLETE')==3
    assert 'MATERIAL_COMPLETE' in names
    assert 'ORDER_COMPLETE' in names
    stage_names=[e.get('stage_name') for e in rt.log if e['event']=='MATERIAL_STAGE_START']
    assert stage_names==['Consolidation','Shipping Staging','Loading']


def test_live_ui_has_material_entity_renderer_and_order_complete_metric():
    html=Path('studio/static/network_simulation.html').read_text()
    assert "id:'materials'" in html
    assert 'function materialStateAt' in html
    assert 'function renderMaterialsAt' in html
    assert "typ==='ORDER_COMPLETE'" in html
    assert 'MATERIAL_MOVE_BEGIN' in html


def test_designer_exports_operational_zone_modes_for_runtime():
    html=Path('studio/static/travel_path_designer.html').read_text()
    assert "input_mode:o.input_mode||'forklift'" in html
    assert "output_mode:o.output_mode||'conveyor'" in html
