from fastapi.testclient import TestClient
from studio import app as appmod
from studio.app import app
from pathlib import Path


def _pkg():
    return {
        'warehouse_id':'wh1','warehouse_name':'PA2',
        'layout':{'racks':[{'id':'R1','bins':[
            {'bin_name':'P056502','storage_type':'500','physical_aisle_id':'PA::P::A05','access_node_id':'ACCESS::PA2:500:P056502'},
        ]}]}
    }


def test_data_page_does_not_require_runtime_apply_for_reconciliation():
    html=Path('studio/static/data_sap.html').read_text(encoding='utf-8')
    assert 'warehouseSimulationStudioProject' not in html
    assert 'Authoritative AI Spatial Builder model detected' in html
    assert '/api/data/sap/reconcile-current' in html
    assert '/api/designer/current-spatial-context' in html
    assert 'Designer and Apply to Simulation are <b>not</b> required for WMS reconciliation' in html
    assert "$('chooseReal').disabled=!context.applied" not in html


def test_reconcile_and_ready_real_wms_before_runtime_apply():
    appmod.APPLIED_DESIGNER_RUNTIME=None
    appmod.DATA_SAP_STATE['selected_mode']='generated'
    appmod.DATA_SAP_STATE['ready_wms_data']=None
    c=TestClient(app)
    rows=[{'warehouse':'PA2','to_number':'100','item':'1','movement_type':'601','material':'MAT1','source_storage_type':'500','source_bin':'P056502','destination_storage_type':'916','destination_bin':'D1','delivery':'DEL1','confirm_datetime':'2026-11-18T06:00:00'}]
    rr=c.post('/api/data/sap/reconcile-context',json={'filename':'wm.xlsx','rows':rows,'package':_pkg()})
    assert rr.status_code==200, rr.text
    rec=rr.json(); assert rec['source_resolved']==1 and rec['source_unresolved']==0
    ready=c.post('/api/data/sap/ready',json={'reconciliation':rec,'accepted_suggestions':[],'allow_partial':False})
    assert ready.status_code==200, ready.text
    assert ready.json()['data_input']['task_count']==1
    ctx=c.get('/api/data/sap/context').json()
    assert ctx['applied'] is False
    assert ctx['selected_mode']=='real_wms'
    assert ctx['real_wms_ready']['ready'] is True


def test_apply_runtime_inherits_prepared_real_wms_when_warehouse_matches():
    appmod.APPLIED_DESIGNER_RUNTIME=None
    appmod.DATA_SAP_STATE['selected_mode']='real_wms'
    appmod.DATA_SAP_STATE['ready_wms_data']={'mode':'real_wms','ready':True,'warehouse_id':'wh1','task_count':1,'workload':[{'to_number':'100','source_access_node_id':'A'}]}
    package={'warehouse_id':'wh1','warehouse_name':'PA2','layout':{'travel_graph':{'nodes':[{'id':'N1'}],'edges':[]}},'demand':{},'supply':{},'scenarios':[],'active_scenario_id':'base','applied_at':'2026-11-18T16:00:00'}
    r=TestClient(app).post('/api/designer/runtime/apply',json={'package':package})
    assert r.status_code==200, r.text
    assert r.json()['data_mode']=='real_wms'
    assert appmod.APPLIED_DESIGNER_RUNTIME['data_input']['mode']=='real_wms'
