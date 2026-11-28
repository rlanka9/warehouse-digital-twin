from fastapi.testclient import TestClient
import studio.app as appmod


def test_applied_runtime_rehydrates_native_designer_project():
    appmod.APPLIED_DESIGNER_RUNTIME={
        'warehouse_id':'wh_test','warehouse_name':'Loaded Warehouse','applied_at':'2026-11-19T12:00:00',
        'process_config':{'outbound':{'enabled':True}},
        'layout':{'name':'Loaded Warehouse','racks':[{'id':'R1'}],'paths':[{'id':'P1'}],'travel_graph':{'nodes':[{'id':'N1'}],'edges':[]}},
        'demand':{'orders_per_hour':10},'supply':{'forklifts':3},'scenarios':[{'id':'s1','name':'Base'}], 'active_scenario_id':'s1'
    }
    c=TestClient(appmod.app)
    r=c.get('/api/designer/runtime/project')
    assert r.status_code==200
    p=r.json()
    assert p['schema']=='warehouse-simulation-project-v1'
    assert p['active_warehouse_id']=='wh_test'
    w=p['warehouses'][0]
    assert w['layout']['racks'][0]['id']=='R1'
    assert w['layout']['paths'][0]['id']=='P1'
    assert w['supply']['forklifts']==3
    assert w['last_applied_at']=='2026-11-19T12:00:00'


def test_simulation_open_designer_requests_applied_runtime_restore():
    text=open('studio/static/network_simulation.html',encoding='utf-8').read()
    assert "/designer?applied_runtime=1&wmsdiag=1" in text


def test_designer_boot_prioritizes_applied_runtime_before_server_project():
    text=open('studio/static/travel_path_designer.html',encoding='utf-8').read()
    boot=text.split('async function bootDesignerProject(){',1)[1]
    assert "params.get('applied_runtime')==='1'" in boot
    assert boot.index("'/api/designer/runtime/project'") < boot.index("await loadServerProject(reference)")
    assert "setDesignerProject(value)" in boot
