from pathlib import Path
from studio.app import _reconcile_wm_rows
from warehouse_des.runtime.runtime import generate_orders


def _package():
    return {
        'warehouse_id':'wh1','warehouse_name':'PA2',
        'layout':{'racks':[{'id':'R1','bins':[
            {'bin_name':'P056502','storage_type':'500','physical_aisle_id':'PA::P::A05','access_node_id':'ACCESS::PA2:500:P056502'},
            {'bin_name':'P056503','storage_type':'500','physical_aisle_id':'PA::P::A05','access_node_id':'ACCESS::PA2:500:P056503'},
        ]}]}
    }


def test_data_sap_reconciliation_exact_identity_and_ai_special_location():
    rows=[
        {'warehouse':'PA2','to_number':'100','item':'1','source_storage_type':'500','source_bin':'P056502','destination_storage_type':'916','destination_bin':'D1','confirm_datetime':'2026-11-18T06:00:00'},
        {'warehouse':'PA2','to_number':'101','item':'1','source_storage_type':'500','source_bin':'HOLDBIN$89','destination_storage_type':'916','destination_bin':'D2','confirm_datetime':'2026-11-18T06:05:00'},
    ]
    r=_reconcile_wm_rows(rows,_package(),'wm.xlsx')
    assert r['source_resolved']==1
    assert r['source_unresolved']==1
    assert r['details'][0]['source_access_node_id']=='ACCESS::PA2:500:P056502'
    assert r['details'][1]['ai_suggestion']['classification']=='SPECIAL_LOCATION'
    assert r['release_time_basis']=='confirmation timestamp proxy'
    assert r['details'][1]['release_min']==5.0


def test_generate_orders_prefers_real_wms_orders_over_generated_demand():
    cfg={'demand':{'orders':99,'release_window_minutes':480,'real_orders':[
        {'id':'TO-1','release_time':10.5,'stops':['A1'],'attributes':{'source':'SAP_WM','delivery':'D1'}},
        {'id':'TO-2','release_time':22,'stops':['A2','A3'],'attributes':{'source':'SAP_WM','delivery':'D2'}},
    ]}}
    orders=generate_orders(cfg)
    assert [o.id for o in orders]==['TO-1','TO-2']
    assert orders[0].release_time==10.5
    assert orders[1].stops==['A2','A3']
    assert orders[0].attributes['source']=='SAP_WM'


def test_simulation_ui_makes_real_data_source_explicit_and_disables_synthetic_demand():
    html=Path('studio/static/network_simulation.html').read_text()
    assert '<h3>Data Source</h3>' in html
    assert 'REAL WMS DATA' in html
    assert "di.mode==='real_wms'" in html
    assert "$('applyDemandSupply').disabled=real" in html
    assert 'Import Reconciled WMS Workload' in html
