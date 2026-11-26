import json
from fastapi.testclient import TestClient
from studio.app import app
from warehouse_des.physical import WarehouseNetwork, adapt_graph_dict

client=TestClient(app)

def test_logical_shipping_anchor_maps_dispatch_and_stage():
    raw={
      "nodes":[
        {"id":"SHIPPING::PA2","node_type":"SHIPPING"},
        {"id":"BIN::PA2::400::W074505","node_type":"BIN","warehouse":"PA2","storage_type":"400","storage_bin":"W074505"},
      ],
      "edges":[{"id":"e1","source":"SHIPPING::PA2","target":"BIN::PA2::400::W074505","distance_ft":100}],
    }
    net=WarehouseNetwork.from_dict(adapt_graph_dict(raw,"PA2"))
    assert net.resolve_location("DISPATCH")=="SHIPPING::PA2"
    assert net.resolve_location("STAGE")=="SHIPPING::PA2"
    assert net.resolve_location("W074505")=="BIN::PA2::400::W074505"


def test_physical_inspect_replaces_invalid_candidates(tmp_path):
    graph={
      "nodes":[
        {"id":"SHIPPING::PA2","node_type":"SHIPPING"},
        {"id":"BIN::PA2::400::W074505","node_type":"BIN","warehouse":"PA2","storage_type":"400","storage_bin":"W074505","zone":"W","is_blocked":False},
        {"id":"BIN::PA2::500::P041305","node_type":"BIN","warehouse":"PA2","storage_type":"500","storage_bin":"P041305","zone":"P","is_blocked":False},
      ],
      "links":[
        {"source":"SHIPPING::PA2","target":"BIN::PA2::400::W074505","distance_ft":100},
        {"source":"SHIPPING::PA2","target":"BIN::PA2::500::P041305","distance_ft":120},
      ],
    }
    p=tmp_path/"pa2.json"
    p.write_text(json.dumps(graph))
    r=client.post("/api/physical/inspect",json={
      "path":str(p),"warehouse":"PA2",
      "candidate_locations":["W074505","P031202"],"limit":12
    })
    assert r.status_code==200, r.text
    x=r.json()
    assert x["candidate_validation"]["missing"]==["P031202"]
    assert "400/W074505" in x["sanitized_candidate_locations"]
    assert "P031202" not in x["sanitized_candidate_locations"]
    assert x["logical_anchors"]["DISPATCH"]=="SHIPPING::PA2"
    assert x["available_pick_bins"]==2


def test_ui_has_graph_pick_location_loader():
    html=client.get("/").text
    assert "Load Operational Pick Locations" in html
    assert "warehouse route network" in html
