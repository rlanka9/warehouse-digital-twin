from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'studio' / 'app.py').read_text(encoding='utf-8')
HUB = (ROOT / 'studio' / 'static' / 'padc_hub.html').read_text(encoding='utf-8')
NAV = (ROOT / 'studio' / 'static' / 'app_nav.js').read_text(encoding='utf-8')


def test_data_route_uses_capability_hub():
    assert '@app.get("/data", response_class=HTMLResponse)' in APP
    data_block = APP.split('@app.get("/data", response_class=HTMLResponse)', 1)[1].split('@app.get("/data/reconcile", response_class=HTMLResponse)', 1)[0]
    assert 'padc_hub.html' in data_block


def test_capability_hub_core_features_preserved():
    for text in [
        'Warehouse Data & Digital Twin Capability Hub',
        '1 · Data Foundation',
        '2 · Historical Replay',
        '3 · AI Spatial Builder',
        'Open AI Spatial Builder',
        '4 · Live Simulation',
        '5 · Optimization',
        '6 · Decision Studio',
        '7 · WMS ↔ Spatial Reconciliation',
        'Open Reconciliation',
        'Workspace Readiness',
        'Inspect Workspace',
    ]:
        assert text in HUB


def test_top_nav_still_exposes_ai_spatial_builder_and_data_sap():
    assert "['AI Spatial Builder', '/spatial-master']" in NAV
    assert "['Data / SAP', '/data']" in NAV
