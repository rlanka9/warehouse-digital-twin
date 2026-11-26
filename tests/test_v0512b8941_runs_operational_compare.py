from fastapi.testclient import TestClient
import studio.app as appmod
from tests.test_v0512b8939_wms_e2e import _package, _workload


def test_operational_time_study_drives_runtime_and_is_persisted_for_runs_compare():
    old=(appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE,
         appmod.ACTIVE_LIVE_SESSION_ID, appmod.LATEST_RUN_ANALYTICS)
    old_sessions=dict(appmod.LIVE_SESSIONS)
    try:
        appmod.APPLIED_DESIGNER_RUNTIME=None; appmod.LATEST_WMS_NETWORK_DIAGNOSTIC=None; appmod.LATEST_WMS_WORKLOAD_SOURCE=None
        appmod.ACTIVE_LIVE_SESSION_ID=None; appmod.LATEST_RUN_ANALYTICS=None; appmod.LIVE_SESSIONS.clear()
        c=TestClient(appmod.app)
        pkg=_package()
        pkg['run_label']='AS-IS · 4 forklifts'
        pkg['supply'].update({
            'forklifts':4,'forklift_speed_ft_s':7.3333333333,'forklift_efficiency':.75,
            'service_time_model':'observed_components','pick_time_seconds':6.89,'confirm_time_seconds':1.10,
            'align_time_seconds':6.24,'seconds_per_level':4.71,'drop_time_seconds':86.49,
            'operational_source':'Warehouse operations time study'
        })
        assert c.post('/api/designer/runtime/apply',json={'package':pkg}).status_code==200
        assert c.post('/api/designer/runtime/import-workload',json=_workload()).status_code==200
        applied=c.get('/api/designer/runtime/applied').json()
        st=c.post('/api/designer/live/start',json={'package':applied}); assert st.status_code==200
        sid=st.json()['session_id']
        scenario=st.json()['scenario']
        assert scenario['picking']['service_time_model']=='observed_components'
        assert scenario['picking']['pick_seconds_per_stop']==6.89
        assert scenario['picking']['confirm_seconds']==1.10
        assert scenario['picking']['align_seconds']==6.24
        assert scenario['picking']['seconds_per_level']==4.71
        assert scenario['picking']['drop_seconds_per_task']==86.49
        assert round(scenario['travel']['forklift_speed_ft_per_sec'],3)==5.5
        out=c.post('/api/live/advance',json={'session_id':sid,'delta_minutes':30,'max_events':200000}); assert out.status_code==200
        assert out.json()['snapshot']['complete'] is True
        ev=appmod.LIVE_SESSIONS[sid]['runtime'].log
        l2=next(e for e in ev if e['event']=='PICK_START' and e.get('bin_level')==2)
        assert round(l2['service_seconds'],2)==18.94  # 6.24 + 6.89 + 1.10 + 4.71
        a=c.get('/api/analytics/latest').json(); op=a['run_inputs']['operational_parameters']
        assert a['run_inputs']['run_label']=='AS-IS · 4 forklifts'
        assert a['run_inputs']['forklifts']==4
        assert op['pick_time_sec']==6.89 and op['confirm_time_sec']==1.10 and op['align_time_sec']==6.24
        assert op['sec_per_level']==4.71 and op['drop_time_sec']==86.49
        assert op['base_speed_mph']==5.0 and op['efficiency_pct']==75.0
        assert op['effective_speed_ft_s']==5.5 and op['handling_efficiency_applied'] is False
        assert a['metrics']['avg_pick_dwell_sec']>0
        assert 'Simulation Runs' in c.get('/runs').text
        h=c.get('/api/analytics/history?limit=5').json()['runs']
        assert h and 'run_inputs' in h[0] and 'metrics' in h[0]
    finally:
        appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE, appmod.ACTIVE_LIVE_SESSION_ID, appmod.LATEST_RUN_ANALYTICS=old
        appmod.LIVE_SESSIONS.clear(); appmod.LIVE_SESSIONS.update(old_sessions)
