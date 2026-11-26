from fastapi.testclient import TestClient
from studio.app import app

client = TestClient(app)

def sample_graph():
    return {
        "graph": {
            "name": "test",
            "nodes": [
                {"id":"start","type":"start","x":0,"y":0,"data":{}},
                {"id":"seize","type":"seize","x":100,"y":0,"data":{"resource":"picker"}},
                {"id":"decision","type":"decision","x":200,"y":0,"data":{"attribute":"has_exception","operator":"==","value":True}},
                {"id":"delay","type":"activity","x":300,"y":0,"data":{"unit":"minutes","duration":{"fixed":1}}},
                {"id":"complete","type":"complete","x":400,"y":0,"data":{}}
            ],
            "edges": [
                {"id":"e1","source":"start","target":"seize","label":""},
                {"id":"e2","source":"seize","target":"decision","label":""},
                {"id":"e3","source":"decision","target":"delay","label":"true"},
                {"id":"e4","source":"decision","target":"complete","label":"false"},
                {"id":"e5","source":"delay","target":"complete","label":""}
            ]
        }
    }

def scenario():
    return {
        "name":"Test","seed":42,
        "resources":{"picker":{"capacity":2},"packer":{"capacity":1},"dock":{"capacity":1}},
        "context":{"walking_speed_ft_per_sec":4,"max_process_steps":1000},
        "demand":{"entities":3,"release_window_minutes":1,"stops":["BIN-A"]}
    }

def test_validate_graph():
    r=client.post("/api/validate",json={"process":sample_graph()})
    assert r.status_code==200
    assert r.json()["valid"] is True

def test_graph_run():
    r=client.post("/api/run",json={"process":sample_graph(),"scenario":scenario()})
    assert r.status_code==200
    assert r.json()["entities_completed"]==3

def test_decision_requires_true_false():
    g=sample_graph()
    g["graph"]["edges"]=[e for e in g["graph"]["edges"] if e["label"]!="false"]
    r=client.post("/api/validate",json={"process":g})
    assert r.json()["valid"] is False
