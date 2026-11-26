from copy import deepcopy
from fastapi.testclient import TestClient
import studio.app as appmod


def test_wms_workload_viewer_endpoint_exposes_trace_fields():
    old = appmod.APPLIED_DESIGNER_RUNTIME
    try:
        appmod.APPLIED_DESIGNER_RUNTIME = {
            "warehouse_id": "PA2",
            "data_input": {
                "mode": "real_wms",
                "ready": True,
                "source_file": "sample.json",
                "release_time_basis": "historical workload",
                "excluded_count": 7,
                "network_excluded_count": 0,
                "network_ready": True,
                "source_workload": [
                    {"task_id": "100-1", "to_number": "100", "item": "1", "material": "MAT1", "source_bin": "A010101", "source_access_node_id": "N1", "release_min": 12.5}
                ],
                "workload": [
                    {"task_id": "100-1", "to_number": "100", "item": "1", "material": "MAT1", "source_bin": "A010101", "source_access_node_id": "N1", "release_min": 12.5}
                ],
            },
        }
        c = TestClient(appmod.app)
        r = c.get("/api/designer/runtime/wms-workload")
        assert r.status_code == 200
        d = r.json()
        assert d["mode"] == "real_wms"
        assert d["summary"]["imported"] == 1
        assert d["summary"]["executable"] == 1
        assert d["summary"]["spatial_excluded"] == 7
        assert d["rows"][0]["network_status"] == "EXECUTABLE"
        assert d["rows"][0]["des_status"] == "WAITING_FOR_RELEASE"
        assert d["rows"][0]["source_access_node_id"] == "N1"
    finally:
        appmod.APPLIED_DESIGNER_RUNTIME = old


def test_simulation_page_contains_wms_viewer_controls():
    s = open("studio/static/network_simulation.html", encoding="utf-8").read()
    assert "View Imported WMS Workload" in s
    assert 'id="wmsWorkloadModal"' in s
    assert 'id="wmsWorkloadBody"' in s
    assert "/api/designer/runtime/wms-workload" in s
    assert "Export visible CSV" in s
