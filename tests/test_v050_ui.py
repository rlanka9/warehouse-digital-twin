from fastapi.testclient import TestClient
from studio.app import app

client = TestClient(app)

def test_studio_index_has_operations_tab():
    r = client.get("/")
    assert r.status_code == 200
    assert "Concurrent Warehouse Runtime" in r.text
    assert 'data-tab="operations"' in r.text
