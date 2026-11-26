from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / 'studio' / 'static' / 'travel_path_designer.html').read_text(encoding='utf-8')


def test_wms_repair_panel_is_persistently_visible():
    assert 'id="wmsRepairPanel" class="wmsRepairPanel show"' in HTML
    assert '.wmsRepairPanel{display:block;' in HTML


def test_wms_repair_panel_has_manual_diagnostic_load_fallback():
    assert 'id="wmsRepairLoadBtn"' in HTML
    assert "$('wmsRepairLoadBtn').onclick=loadWmsCoverageDiagnostic" in HTML
    assert 'Load Latest WMS Diagnostic' in HTML


def test_update_panel_does_not_hide_when_no_query_flag():
    start = HTML.index('function updateWmsRepairPanel()')
    end = HTML.index('function updateDiagnosticStatus()', start)
    fn = HTML[start:end]
    assert "panel.classList.remove('show')" not in fn
    assert "panel.classList.add('show')" in fn
