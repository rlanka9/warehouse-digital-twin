from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from fastapi.testclient import TestClient

from studio import app as appmod


def test_project_library_revisions_and_concurrent_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, "PERSISTENT_DATA_ROOT", tmp_path)
    client = TestClient(appmod.app)
    project = {
        "schema": "warehouse-simulation-project-v1", "id": "portfolio:1",
        "name": "Portfolio", "active_warehouse_id": "a",
        "warehouses": [{"id": "a", "layout": {"parking_positions": [
            {"id": "parking-a", "type": "parking_position", "enabled": True, "x_ft": 10, "y_ft": 20}
        ]}}, {"id": "b", "layout": {}}],
    }
    url = "/api/designer/project"

    def save(revision, **fields):
        return client.put(url, json={"project": {**project, **fields}, "expected_revision": revision})

    first = save(0)
    assert first.status_code == 200, first.text
    assert first.json()["revision"] == 1
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda name: save(1, name=name), ("One", "Two")))
    assert sorted(response.status_code for response in results) == [200, 409]
    assert next(response for response in results if response.status_code == 409).json()["detail"]["current_revision"] == 2
    saved = client.get(url, params={"project_id": project["id"]}).json()
    assert saved["revision"] == 2
    assert saved["project"]["warehouses"] == project["warehouses"]
    assert saved["project"]["id"] == project["id"]
    assert save(0, id="portfolio:2").status_code == 200
    library = client.get("/api/designer/projects").json()["projects"]
    assert {item["id"] for item in library} == {"portfolio:1", "portfolio:2"}
    assert all(item["modified_at"] and item["size_bytes"] for item in library)

    # Import a fresh application in a separate process with the same data root.
    result = subprocess.run(
        [sys.executable, "-c", """
from fastapi.testclient import TestClient
from studio.app import app
response = TestClient(app).get('/api/designer/project', params={'project_id': 'portfolio:1'})
assert response.status_code == 200, response.text
assert response.json()['revision'] == 2
assert response.json()['project']['active_warehouse_id'] == 'a'
first, second = response.json()['project']['warehouses']
assert first['layout']['parking_positions'][0]['id'] == 'parking-a'
assert 'parking_positions' not in second['layout']
"""],
        env={**os.environ, "WDT_DATA_DIR": str(tmp_path)}, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


if os.environ.get("WDT_RECOVERED_PADC_PROJECT"):
    def test_recovered_padc_project_recovers_after_backend_process_restart(tmp_path):
        source = Path(os.environ["WDT_RECOVERED_PADC_PROJECT"]).resolve(strict=True)
        fixture = tmp_path / source.name
        shutil.copy2(source, fixture)
        script = """
import json
from pathlib import Path
import sys
from fastapi.testclient import TestClient
from studio.app import app

fixture = json.loads(Path(sys.argv[1]).read_bytes())
project_id = fixture.get('id') or fixture.get('project_id')
if not project_id:
    project_id = fixture['id'] = 'padc-restart-acceptance'
warehouse = next(w for w in fixture['warehouses'] if w['id'] == 'wh_spatial_warehouse')
assert any(p['id'] == 'tcp_p2re6h' and p.get('enabled') is not False
           for p in warehouse['layout']['traffic_policy_points'])
with TestClient(app) as client:
    if sys.argv[2] == 'save':
        response = client.put('/api/designer/project', json={'project': fixture, 'expected_revision': 0})
    else:
        response = client.get('/api/designer/project', params={'project_id': project_id})
    assert response.status_code == 200, response.status_code
    saved = response.json()
    assert saved['revision'] == 1
    if sys.argv[2] == 'recover':
        assert saved['project'] == fixture
    print(json.dumps({'id': saved['id'], 'revision': saved['revision'],
                      'size_bytes': saved['size_bytes'], 'modified_at': saved['modified_at']}))
"""
        results = []
        for action in ("save", "recover"):
            process = subprocess.run(
                [sys.executable, "-c", script, str(fixture), action],
                env={**os.environ, "WDT_DATA_DIR": str(tmp_path / "restart-store")},
                capture_output=True, text=True, timeout=120,
            )
            assert process.returncode == 0, process.stderr
            results.append(json.loads(process.stdout))
        assert results[0] == results[1]
