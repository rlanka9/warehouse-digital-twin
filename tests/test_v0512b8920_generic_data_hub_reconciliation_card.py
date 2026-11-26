from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = ROOT / 'studio' / 'static' / 'padc_hub.html'
APP = ROOT / 'studio' / 'app.py'


def test_data_hub_is_generic_and_has_reconciliation_card():
    s = HUB.read_text(encoding='utf-8')
    assert 'Warehouse Data & Digital Twin Capability Hub' in s
    assert '7 · WMS ↔ Spatial Reconciliation' in s
    assert 'Open Reconciliation →' in s
    assert 'href="/data/reconcile"' in s
    assert 'PADC Capability Hub' not in s
    assert 'PADC ·' not in s
    assert '>PADC<' not in s
    assert 'work/PA2/' not in s
    assert '/api/workspace/status' in s


def test_reconciliation_is_secondary_data_route():
    s = APP.read_text(encoding='utf-8')
    assert '@app.get("/data", response_class=HTMLResponse)' in s
    assert 'padc_hub.html' in s
    assert '@app.get("/data/reconcile", response_class=HTMLResponse)' in s
    assert 'data_reconcile.html' in s
    assert '@app.get("/api/workspace/status")' in s
