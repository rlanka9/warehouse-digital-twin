from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'studio' / 'app.py').read_text(encoding='utf-8')
NAV = (ROOT / 'studio' / 'static' / 'app_nav.js').read_text(encoding='utf-8')
HUB = (ROOT / 'studio' / 'static' / 'padc_hub.html').read_text(encoding='utf-8')


def test_spatial_builder_and_data_sap_are_separate_product_capabilities():
    assert '@app.get("/spatial-master")' in APP
    assert 'static" / "spatial_master.html' in APP
    assert '@app.get("/data", response_class=HTMLResponse)' in APP
    data_block = APP.split('@app.get("/data", response_class=HTMLResponse)', 1)[1].split('@app.get("/spatial-master")', 1)[0]
    assert 'padc_hub.html' in data_block
    assert '3 · AI Spatial Builder' in HUB
    assert 'href="/spatial-master"' in HUB


def test_navigation_exposes_both_capabilities():
    assert "['AI Spatial Builder', '/spatial-master']" in NAV
    assert "['Data / SAP', '/data']" in NAV
