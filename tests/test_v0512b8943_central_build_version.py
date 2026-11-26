from fastapi.testclient import TestClient
from studio.app import app
from studio.build_info import BUILD_VERSION, BUILD_NUMBER
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_build_info_endpoint_is_authoritative():
    c = TestClient(app)
    d = c.get('/api/build-info').json()
    assert d['build_version'] == BUILD_VERSION
    assert d['build_number'] == BUILD_NUMBER
    h = c.get('/api/health').json()
    assert h['build_version'] == BUILD_VERSION


def test_navigation_and_pages_use_dynamic_build_version():
    nav = (ROOT/'studio/static/app_nav.js').read_text(encoding='utf-8')
    assert '/api/build-info' in nav
    assert 'data-build-version' in nav
    for name in ['travel_path_designer.html','data_reconcile.html','data_sap.html','spatial_master.html']:
        html = (ROOT/'studio/static'/name).read_text(encoding='utf-8')
        assert 'data-build-version' in html
        assert 'v51.2B.8.9.35' not in html or name != 'travel_path_designer.html'


def test_client_json_exports_stamp_build_metadata():
    designer=(ROOT/'studio/static/travel_path_designer.html').read_text(encoding='utf-8')
    reconcile=(ROOT/'studio/static/data_reconcile.html').read_text(encoding='utf-8')
    assert 'payload.build_version=window.WDT_BUILD_VERSION' in designer
    assert "build_version:window.WDT_BUILD_VERSION" in reconcile
