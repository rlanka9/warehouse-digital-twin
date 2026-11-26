import csv
import json
from pathlib import Path

from fastapi.testclient import TestClient
from studio.app import app
from warehouse_des.physical import WarehouseNetwork, adapt_graph_dict
from warehouse_des.runtime.strategies import zone_of, aisle_of

client = TestClient(app)


def _write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def test_storage_type_bin_identity_resolves_duplicate_bin_names():
    raw = {
        "nodes": [
            {"id": "SHIPPING::PA2", "node_type": "SHIPPING"},
            {"id": "BIN::PA2::400::6108567612", "node_type": "BIN", "warehouse": "PA2", "storage_type": "400", "storage_bin": "6108567612"},
            {"id": "BIN::PA2::500::6108567612", "node_type": "BIN", "warehouse": "PA2", "storage_type": "500", "storage_bin": "6108567612"},
        ],
        "edges": [
            {"source": "SHIPPING::PA2", "target": "BIN::PA2::400::6108567612", "distance_ft": 100},
            {"source": "SHIPPING::PA2", "target": "BIN::PA2::500::6108567612", "distance_ft": 120},
        ],
    }
    net = WarehouseNetwork.from_dict(adapt_graph_dict(raw, "PA2"))
    result = net.validate_locations(["6108567612"])
    assert result["ambiguous"] == ["6108567612"]
    assert net.resolve_location("400/6108567612") == "BIN::PA2::400::6108567612"
    assert net.resolve_location("500/6108567612") == "BIN::PA2::500::6108567612"


def test_inspect_prefers_historical_outbound_picks_and_intersects_graph(tmp_path):
    root = tmp_path / "work" / "PA2" / "20260101_20260801"
    graph_dir = root / "graph"
    graph_dir.mkdir(parents=True)
    graph = {
        "nodes": [
            {"id": "SHIPPING::PA2", "node_type": "SHIPPING"},
            {"id": "BIN::PA2::400::W074505", "node_type": "BIN", "warehouse": "PA2", "storage_type": "400", "storage_bin": "W074505", "zone": "W"},
            {"id": "BIN::PA2::500::P041305", "node_type": "BIN", "warehouse": "PA2", "storage_type": "500", "storage_bin": "P041305", "zone": "P"},
            {"id": "BIN::PA2::400::NEVERPICK", "node_type": "BIN", "warehouse": "PA2", "storage_type": "400", "storage_bin": "NEVERPICK", "zone": "N"},
        ],
        "links": [
            {"source": "SHIPPING::PA2", "target": "BIN::PA2::400::W074505", "distance_ft": 100},
            {"source": "SHIPPING::PA2", "target": "BIN::PA2::500::P041305", "distance_ft": 120},
            {"source": "SHIPPING::PA2", "target": "BIN::PA2::400::NEVERPICK", "distance_ft": 140},
        ],
    }
    graph_path = graph_dir / "pa2_physical.json"
    graph_path.write_text(json.dumps(graph))

    _write_csv(root / "raw" / "LTAK.csv", ["LGNUM", "TANUM", "BWLVS"], [
        {"LGNUM": "PA2", "TANUM": "1", "BWLVS": "601"},
        {"LGNUM": "PA2", "TANUM": "2", "BWLVS": "601"},
        {"LGNUM": "PA2", "TANUM": "3", "BWLVS": "999"},
    ])
    _write_csv(root / "raw" / "LTAP.csv", ["LGNUM", "TANUM", "VLTYP", "VLPLA"], [
        {"LGNUM": "PA2", "TANUM": "1", "VLTYP": "400", "VLPLA": "W074505"},
        {"LGNUM": "PA2", "TANUM": "2", "VLTYP": "400", "VLPLA": "W074505"},
        {"LGNUM": "PA2", "TANUM": "2", "VLTYP": "500", "VLPLA": "P041305"},
        {"LGNUM": "PA2", "TANUM": "3", "VLTYP": "400", "VLPLA": "NEVERPICK"},
        {"LGNUM": "PA2", "TANUM": "2", "VLTYP": "400", "VLPLA": "MISSING_FROM_GRAPH"},
    ])

    r = client.post("/api/physical/inspect", json={
        "path": str(graph_path),
        "warehouse": "PA2",
        "candidate_locations": ["W074505", "6108567612"],
        "candidate_source": "auto",
        "limit": 12,
    })
    assert r.status_code == 200, r.text
    x = r.json()
    assert x["candidate_source_used"] == "historical_outbound_picks"
    assert x["historical"]["matched_rows"] == 3
    assert x["historical"]["unique_locations"] == 2
    assert x["recommended_pick_locations"][:2] == ["400/W074505", "500/P041305"]
    assert "400/NEVERPICK" not in x["recommended_pick_locations"]
    assert x["sanitized_candidate_locations"][0] == "400/W074505"


def test_business_identity_keeps_zone_and_aisle_semantics():
    assert zone_of("400/W074505") == "W"
    assert aisle_of("400/W074505") == "W07"
    assert zone_of("BIN::PA2::500::P041305") == "P"
    assert aisle_of("BIN::PA2::500::P041305") == "P04"


def test_ui_exposes_operational_candidate_source():
    html = client.get("/").text
    assert "Load Operational Pick Locations" in html
    assert "Historical outbound picks only" in html
    assert "storage type/bin" in html
