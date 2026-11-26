from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "studio" / "static" / "travel_path_designer.html").read_text()

def test_applied_runtime_auto_activates_wms_repair_mode():
    assert "params.get('wmsdiag')==='1'||appliedRuntimeLoaded" in HTML
    assert "setTimeout(loadWmsCoverageDiagnostic,250)" in HTML
    assert "WMS Network Repair" in HTML
