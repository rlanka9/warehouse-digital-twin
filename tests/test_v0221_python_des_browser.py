from fastapi.testclient import TestClient
from studio.app import app

def test_python_des_page():
    c=TestClient(app); r=c.get('/python-des'); assert r.status_code==200; assert 'Python DES Viewer' in r.text

def test_python_des_synthetic_api():
    c=TestClient(app); d=c.get('/api/v022/synthetic-run?resources=3').json()
    assert d['authority']=='python' and d['data']=='synthetic'
    assert d['summary']['tasks_released']==6 and d['summary']['tasks_completed']==6
    assert any(e['event_type']=='TASK_ASSIGNED' for e in d['events'])
    assert any(e['event_type']=='AISLE_ENTER' for e in d['events'])
