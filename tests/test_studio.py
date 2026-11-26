from fastapi.testclient import TestClient
from studio.app import app

client = TestClient(app)

def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["version"] == "0.9.0"

def test_sample_run():
    sample = client.get("/api/sample").json()
    sample["scenario"]["demand"]["entities"] = 5
    r = client.post("/api/run", json=sample)
    assert r.status_code == 200
    body = r.json()
    assert body["entities_completed"] == 5
    assert body["events"] > 0

def test_experiment():
    sample = client.get("/api/sample").json()
    sample["scenario"]["demand"]["entities"] = 3
    payload = {**sample, "picker_values": [2, 3], "dock_values": [1, 2]}
    r = client.post("/api/experiment", json=payload)
    assert r.status_code == 200
    assert len(r.json()["runs"]) == 4
