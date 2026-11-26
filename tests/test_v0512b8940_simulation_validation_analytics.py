from fastapi.testclient import TestClient
import studio.app as appmod
from tests.test_v0512b8939_wms_e2e import _package, _workload


def test_as_is_validation_stats_from_completed_wms_run_and_observed_compare():
    old=(appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE,
         appmod.ACTIVE_LIVE_SESSION_ID, appmod.LATEST_RUN_ANALYTICS, dict(appmod.OBSERVED_ASIS_BASELINE))
    old_sessions=dict(appmod.LIVE_SESSIONS)
    try:
        appmod.APPLIED_DESIGNER_RUNTIME=None; appmod.LATEST_WMS_NETWORK_DIAGNOSTIC=None; appmod.LATEST_WMS_WORKLOAD_SOURCE=None
        appmod.ACTIVE_LIVE_SESSION_ID=None; appmod.LATEST_RUN_ANALYTICS=None; appmod.OBSERVED_ASIS_BASELINE={}; appmod.LIVE_SESSIONS.clear()
        c=TestClient(appmod.app)
        assert c.post('/api/designer/runtime/apply',json={'package':_package()}).status_code==200
        assert c.post('/api/designer/runtime/import-workload',json=_workload()).status_code==200
        pkg=c.get('/api/designer/runtime/applied').json()
        start=c.post('/api/designer/live/start',json={'package':pkg}).json(); sid=start['session_id']
        out=c.post('/api/live/advance',json={'session_id':sid,'delta_minutes':10,'max_events':200000})
        assert out.status_code==200 and out.json()['snapshot']['complete'] is True
        a=c.get('/api/analytics/latest'); assert a.status_code==200; d=a.json()
        assert d['schema']=='warehouse-run-analytics-v1'
        assert d['metrics']['orders_completed']==2
        assert d['metrics']['tasks_completed']==2
        assert d['metrics']['orders_per_hour']>0
        assert d['metrics']['total_distance_ft']>0
        assert d['metrics']['p95_order_cycle_min']>=d['metrics']['avg_order_cycle_min']
        assert d['coverage']['network_coverage_pct']==100.0
        assert len(d['hourly'])>=1 and len(d['workers'])==1
        observed={'metrics':{'orders_per_hour':d['metrics']['orders_per_hour'],'avg_order_cycle_min':d['metrics']['avg_order_cycle_min']},'source':'validated time study'}
        assert c.post('/api/analytics/observed-baseline',json=observed).status_code==200
        d=c.get('/api/analytics/latest').json()
        assert d['comparison']['metrics_scored']==2
        assert d['comparison']['fidelity_score']==100.0
        html=c.get('/analytics').text
        assert 'AS-IS Simulation Validation' in html and 'Hourly Throughput & Backlog' in html and 'Observed AS-IS Baseline' in html
    finally:
        (appmod.APPLIED_DESIGNER_RUNTIME, appmod.LATEST_WMS_NETWORK_DIAGNOSTIC, appmod.LATEST_WMS_WORKLOAD_SOURCE,
         appmod.ACTIVE_LIVE_SESSION_ID, appmod.LATEST_RUN_ANALYTICS, baseline)=old
        appmod.OBSERVED_ASIS_BASELINE=baseline
        appmod.LIVE_SESSIONS.clear(); appmod.LIVE_SESSIONS.update(old_sessions)
