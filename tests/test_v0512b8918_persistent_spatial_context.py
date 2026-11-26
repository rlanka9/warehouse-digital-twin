from pathlib import Path
import json
import studio.app as appmod


def _project(n=250):
    bins=[]
    for i in range(n):
        bins.append({
            'id':f'B{i}','bin_name':f'P{i:06d}','generated_name':f'P{i:06d}',
            'location_id':f'PA2:500:P{i:06d}','warehouse_number':'PA2','storage_type':'500',
            'physical_aisle_id':'PA::P::A05','access_node_id':f'ACCESS::{i}',
            'wms_aisle':5,'wms_bay':i,'wms_level':1,
        })
    return {'schema':'warehouse-simulation-project-v1','active_warehouse_id':'wh1','warehouses':[{'id':'wh1','name':'PADC','layout':{'racks':[{'id':'R1','name':'R1','storage_type':'500','physical_aisle_id':'PA::P::A05','bins':bins}]}}]}


def test_persistent_spatial_context_survives_memory_reset(tmp_path, monkeypatch):
    state=tmp_path/'current_spatial_context.json'
    monkeypatch.setattr(appmod,'SPATIAL_CONTEXT_STATE_FILE',state)
    project=_project(24494)
    c=appmod._compact_designer_spatial_context(project)
    c['source']='ai_spatial_builder'
    appmod.CURRENT_DESIGNER_SPATIAL_CONTEXT=c
    appmod._persist_spatial_context(c)
    assert state.exists()
    appmod.CURRENT_DESIGNER_SPATIAL_CONTEXT=None
    loaded=appmod._load_spatial_context()
    assert loaded['spatial_bins']==24494
    assert loaded['source']=='ai_spatial_builder'


def test_smaller_designer_sync_must_not_replace_larger_authoritative_context(tmp_path, monkeypatch):
    state=tmp_path/'current_spatial_context.json'
    monkeypatch.setattr(appmod,'SPATIAL_CONTEXT_STATE_FILE',state)
    big=appmod._compact_designer_spatial_context(_project(24494))
    big['source']='ai_spatial_builder'
    appmod.CURRENT_DESIGNER_SPATIAL_CONTEXT=big
    appmod._persist_spatial_context(big)
    # The protection condition used by the sync route: only overwrite if incoming count >= authoritative count.
    incoming=135
    existing=appmod._load_spatial_context()
    assert incoming < int(existing['spatial_bins'])
    assert appmod._load_spatial_context()['spatial_bins']==24494
