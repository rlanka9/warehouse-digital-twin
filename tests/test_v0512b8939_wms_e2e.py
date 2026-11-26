from fastapi.testclient import TestClient
import studio.app as appmod


def _package():
    return {
        'schema':'warehouse-simulation-runtime-v3','warehouse_id':'W1','warehouse_name':'E2E WMS',
        'layout':{
            'travel_graph':{
                'nodes':[
                    {'id':'N0','type':'intersection','x_ft':0,'y_ft':0},
                    {'id':'RACK:R1:B1:A','type':'rack_access','x_ft':50,'y_ft':0,'rack_id':'R1','bay':1},
                    {'id':'RACK:R2:B1:A','type':'rack_access','x_ft':100,'y_ft':0,'rack_id':'R2','bay':1},
                ],
                'edges':[
                    {'id':'e01','from':'N0','to':'RACK:R1:B1:A','length_ft':50,'modes':['forklift']},
                    {'id':'e10','from':'RACK:R1:B1:A','to':'N0','length_ft':50,'modes':['forklift']},
                    {'id':'e02','from':'N0','to':'RACK:R2:B1:A','length_ft':100,'modes':['forklift']},
                    {'id':'e20','from':'RACK:R2:B1:A','to':'N0','length_ft':100,'modes':['forklift']},
                ]
            },
            'racks':[
                {'id':'R1','name':'Rack1','bins':[{'id':'b1','bin_name':'A010101','generated_name':'A010101','bay':1,'level':1,'storage_type':'500'}]},
                {'id':'R2','name':'Rack2','bins':[{'id':'b2','bin_name':'A020101','generated_name':'A020101','bay':1,'level':2,'storage_type':'500'}]},
            ]
        },
        'demand':{'shift_hours':1,'orders_per_hour':1,'avg_lines_per_order':1,'seed':42},
        'supply':{'forklifts':1,'pickers':0,'forklift_speed_ft_s':5,'forklift_efficiency':1,'pick_seconds_per_stop':12,'drop_seconds_per_task':5},
        'process_config':{}
    }


def _workload():
    return {
        'schema':'warehouse-real-workload-v1','wms_source_file':'e2e.json','exported_at':'2026-11-21T12:00:00',
        'spatial_model':{'warehouse_id':'W1'},
        'reconciliation':{'release_time_basis':'historical','excluded_tasks':0,'coverage_pct':100},
        'tasks':[
            {'task_id':'T1','to_number':'TO100','item':'001','material':'MAT1','source_bin':'A010101','source_access_node_id':'RACK:R1:B1:A','release_min':0},
            {'task_id':'T2','to_number':'TO100','item':'002','material':'MAT2','source_bin':'A020101','source_access_node_id':'RACK:R2:B1:A','release_min':0},
            {'task_id':'T3','to_number':'TO200','item':'001','material':'MAT3','source_bin':'A010101','source_access_node_id':'RACK:R1:B1:A','release_min':5},
        ]
    }


def test_real_wms_end_to_end_historical_release_route_complete_and_viewer_trace():
    old=(appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE, appmod.ACTIVE_LIVE_SESSION_ID)
    old_sessions=dict(appmod.LIVE_SESSIONS)
    try:
        appmod.APPLIED_DESIGNER_RUNTIME=None
        appmod.LATEST_WMS_NETWORK_DIAGNOSTIC=None
        appmod.LATEST_WMS_WORKLOAD_SOURCE=None
        appmod.ACTIVE_LIVE_SESSION_ID=None
        appmod.LIVE_SESSIONS.clear()
        c=TestClient(appmod.app)
        r=c.post('/api/designer/runtime/apply',json={'package':_package()})
        assert r.status_code==200
        r=c.post('/api/designer/runtime/import-workload',json=_workload())
        assert r.status_code==200
        d=r.json()
        assert d['imported_tasks']==3 and d['unreachable_tasks']==0
        assert d['network_diagnostic']['coverage_pct']==100.0

        pkg=c.get('/api/designer/runtime/applied').json()
        r=c.post('/api/designer/live/start',json={'package':pkg})
        assert r.status_code==200
        start=r.json()
        sid=start['session_id']
        assert any(e['event']=='ORDER_RELEASED' and e.get('order_id')=='TO100' and e['time_min']==0 for e in start['events'])
        assert not any(e['event']=='ORDER_RELEASED' and e.get('order_id')=='TO200' for e in start['events'])

        r=c.post('/api/live/advance',json={'session_id':sid,'delta_minutes':10,'max_events':200000})
        assert r.status_code==200
        out=r.json(); snap=out['snapshot']
        assert snap['complete'] is True
        assert snap['summary']['orders']==2
        assert snap['summary']['orders_completed']==2
        assert snap['summary']['tasks_created']==2
        assert snap['summary']['tasks_completed']==2
        assert snap['summary']['physical_network_enabled'] is True
        assert snap['summary']['total_distance_ft'] > 0
        all_events=appmod.LIVE_SESSIONS[sid]['runtime'].log
        release_200=next(e for e in all_events if e['event']=='ORDER_RELEASED' and e.get('order_id')=='TO200')
        assert release_200['time_min']==5.0
        created_100=next(e for e in all_events if e['event']=='TASK_CREATED' and e.get('task_id')=='T-TO100')
        assert created_100['stops']==['RACK:R1:B1:A','RACK:R2:B1:A']
        assert any(e['event']=='TASK_ASSIGNED' and e.get('worker_id')=='FORKLIFT-001' for e in all_events)
        assert any(e['event']=='ORDER_COMPLETE' and e.get('order_id')=='TO200' for e in all_events)

        viewer=c.get('/api/designer/runtime/wms-workload')
        assert viewer.status_code==200
        rows=viewer.json()['rows']
        assert len(rows)==3
        assert {r['des_status'] for r in rows}=={'COMPLETED'}
        assert {r['assigned_resource'] for r in rows}=={'FORKLIFT-001'}
        assert {r['des_task_id'] for r in rows}=={'T-TO100','T-TO200'}
    finally:
        appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE, appmod.ACTIVE_LIVE_SESSION_ID=old
        appmod.LIVE_SESSIONS.clear(); appmod.LIVE_SESSIONS.update(old_sessions)
