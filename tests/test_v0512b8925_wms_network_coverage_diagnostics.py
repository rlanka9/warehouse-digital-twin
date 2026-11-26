from pathlib import Path

from studio.app import _wms_network_diagnostic


def test_wms_network_diagnostic_groups_unreachable_tasks_and_suggests_bridge():
    pkg={
        'warehouse_id':'W1','warehouse_name':'Demo',
        'layout':{
            'canvas':{'feet_per_px':1.0},
            'travel_graph':{
                'nodes':[
                    {'id':'N1','x_ft':0,'y_ft':0,'type':'intersection'},
                    {'id':'RACK:R1:B1:A','x_ft':2,'y_ft':0,'type':'rack_access','rack_id':'R1','bay':1},
                    {'id':'N2','x_ft':20,'y_ft':0,'type':'intersection'},
                    {'id':'RACK:R2:B1:A','x_ft':22,'y_ft':0,'type':'rack_access','rack_id':'R2','bay':1},
                ],
                'edges':[
                    {'from':'N1','to':'RACK:R1:B1:A','modes':['forklift']},
                    {'from':'RACK:R1:B1:A','to':'N1','modes':['forklift']},
                    {'from':'N2','to':'RACK:R2:B1:A','modes':['forklift']},
                    {'from':'RACK:R2:B1:A','to':'N2','modes':['forklift']},
                ]
            },
            'racks':[
                {'id':'R1','name':'A01 LEFT','physical_aisle_id':'A01','bins':[{'bin_name':'A010101','bay':1,'storage_type':'500','physical_aisle_id':'A01'}]},
                {'id':'R2','name':'A02 LEFT','physical_aisle_id':'A02','bins':[{'bin_name':'A020101','bay':1,'storage_type':'500','physical_aisle_id':'A02'}]},
            ]
        }
    }
    tasks=[
        {'task_id':'T1','source_bin':'A010101'},
        {'task_id':'T2','source_bin':'A020101'},
    ]
    d=_wms_network_diagnostic(pkg,tasks,{'T1'},'N1')
    assert d['total_workload_tasks']==2
    assert d['executable_tasks']==1
    assert d['network_excluded_tasks']==1
    assert d['forklift_components']==2
    g=d['affected_groups'][0]
    assert g['group_id']=='A02'
    assert g['task_count']==1
    assert g['reasons']['DISCONNECTED_COMPONENT']==1
    assert g['bridge_suggestion']['gap_ft']==18.0
    assert g['rack_ids']==['R2']


def test_simulation_and_designer_expose_workload_driven_network_diagnostics():
    root=Path(__file__).resolve().parents[1]
    sim=(root/'studio/static/network_simulation.html').read_text()
    designer=(root/'studio/static/travel_path_designer.html').read_text()
    app=(root/'studio/app.py').read_text()
    assert 'WMS Network Coverage' in sim
    assert 'Open in Designer' in sim
    assert 'Export Diagnostic JSON' in sim
    assert '/api/designer/runtime/wms-network-diagnostics' in app
    assert 'Load WMS Coverage Diagnostic' in designer
    assert 'wmsImpacted' in designer
    assert "kind:'wms_workload'" in designer
