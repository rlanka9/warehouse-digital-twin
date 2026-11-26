from fastapi.testclient import TestClient
import studio.app as appmod
from tests.test_v0512b8939_wms_e2e import _package, _workload


def test_fixed_horizon_run_is_persisted_with_backlog(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, 'ANALYTICS_RUN_DIR', tmp_path / 'runs')
    old=(appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE,
         appmod.ACTIVE_LIVE_SESSION_ID, appmod.LATEST_RUN_ANALYTICS)
    old_sessions=dict(appmod.LIVE_SESSIONS)
    try:
        appmod.APPLIED_DESIGNER_RUNTIME=None; appmod.LATEST_WMS_NETWORK_DIAGNOSTIC=None; appmod.LATEST_WMS_WORKLOAD_SOURCE=None
        appmod.ACTIVE_LIVE_SESSION_ID=None; appmod.LATEST_RUN_ANALYTICS=None; appmod.LIVE_SESSIONS.clear()
        c=TestClient(appmod.app)
        pkg=_package(); pkg['run_label']='Horizon persistence test'
        pkg['supply']['forklifts']=1
        assert c.post('/api/designer/runtime/apply',json={'package':pkg}).status_code==200
        assert c.post('/api/designer/runtime/import-workload',json=_workload()).status_code==200
        applied=c.get('/api/designer/runtime/applied').json()
        st=c.post('/api/designer/live/start',json={'package':applied}); assert st.status_code==200
        sid=st.json()['session_id']
        # End a deliberately short study while the DES still has future work.
        out=c.post('/api/live/advance',json={'session_id':sid,'delta_minutes':0.05,'horizon_min':0.05,'max_events':200000})
        assert out.status_code==200
        body=out.json()
        assert body['run_saved'] is True
        assert body['completion_reason']=='HORIZON_COMPLETE'
        a=c.get('/api/analytics/latest').json()
        assert a['complete'] is True
        assert a['completion_reason']=='HORIZON_COMPLETE'
        assert a['simulation_end_min']==0.05
        h=c.get('/api/analytics/history?limit=5').json()['runs']
        assert len(h)==1
        assert h[0]['run_inputs']['run_label']=='Horizon persistence test'
        # Polling the horizon again must not create duplicate persisted runs.
        out2=c.post('/api/live/advance',json={'session_id':sid,'delta_minutes':0,'horizon_min':0.05,'max_events':200000})
        assert out2.status_code==200 and out2.json()['run_saved'] is True
        h2=c.get('/api/analytics/history?limit=5').json()['runs']
        assert len(h2)==1
    finally:
        appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE, appmod.ACTIVE_LIVE_SESSION_ID, appmod.LATEST_RUN_ANALYTICS=old
        appmod.LIVE_SESSIONS.clear(); appmod.LIVE_SESSIONS.update(old_sessions)
