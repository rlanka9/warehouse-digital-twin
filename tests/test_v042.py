from pathlib import Path
from warehouse_des.core import Environment, Resource
from warehouse_des.model import Entity
from warehouse_des.process.engine import ProcessEngine
from warehouse_des.process.model import ProcessModel
from fastapi.testclient import TestClient
from studio.app import app

client = TestClient(app)

def test_health_042():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["version"] == "0.9.0"

def test_pick_tour_engine_three_stops():
    env = Environment()
    resources = {"picker": Resource(env, 1, "picker")}
    log = []
    eng = ProcessEngine(env, resources, log, seed=1, context={"walking_speed_ft_per_sec":4})
    raw = {"process":{"name":"x","entity_type":"order","steps":[
        {"id":"tour","type":"pick_tour","resource":"picker","stops":"$pick_stops",
         "picking_strategy":"as_listed","distance_per_leg_ft":120,"return_distance_ft":120,
         "pick_unit":"seconds","pick_duration":{"fixed":12}},
        {"id":"done","type":"complete"}
    ]}}
    model = ProcessModel.from_dict(raw)
    e = Entity("O1", attributes={"pick_stops":["A","B","C"]})
    env.process(eng.run(e, model))
    env.run()
    picks=[x for x in log if x["event"]=="PICK_COMPLETE"]
    assert len(picks)==3
    assert [x["stop"] for x in picks]==["A","B","C"]
    assert e.completed_at is not None

def test_pick_tour_reverse_strategy():
    env = Environment()
    resources = {"picker": Resource(env, 1, "picker")}
    log = []
    eng = ProcessEngine(env, resources, log, seed=1)
    raw = {"process":{"name":"x","entity_type":"order","steps":[
        {"id":"tour","type":"pick_tour","resource":"picker","stops":"$pick_stops",
         "picking_strategy":"reverse","distance_per_leg_ft":0,"return_distance_ft":0,
         "pick_unit":"seconds","pick_duration":{"fixed":0}},
        {"id":"done","type":"complete"}]}}
    e=Entity("O1",attributes={"pick_stops":["A","B","C"]})
    env.process(eng.run(e, ProcessModel.from_dict(raw))); env.run()
    picks=[x["stop"] for x in log if x["event"]=="PICK_COMPLETE"]
    assert picks==["C","B","A"]

def test_graph_compiler_accepts_warehouse_nodes():
    graph={"graph":{"name":"warehouse","nodes":[
        {"id":"start","type":"start","x":0,"y":0,"data":{}},
        {"id":"tour","type":"pick_tour","x":1,"y":0,"data":{"resource":"picker"}},
        {"id":"pack","type":"pack","x":2,"y":0,"data":{"resource":"packer"}},
        {"id":"load","type":"load","x":3,"y":0,"data":{"resource":"dock"}},
        {"id":"done","type":"complete","x":4,"y":0,"data":{}}
    ],"edges":[
        {"id":"e1","source":"start","target":"tour","label":""},
        {"id":"e2","source":"tour","target":"pack","label":""},
        {"id":"e3","source":"pack","target":"load","label":""},
        {"id":"e4","source":"load","target":"done","label":""}
    ]}}
    r=client.post("/api/validate",json={"process":graph})
    assert r.status_code==200
    assert r.json()["valid"] is True
