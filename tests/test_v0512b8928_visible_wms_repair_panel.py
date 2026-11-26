from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HTML=(ROOT/'studio/static/travel_path_designer.html').read_text(encoding='utf-8')


def test_wms_repair_panel_is_visible_and_actionable_in_designer():
    assert 'id="wmsRepairPanel"' in HTML
    assert 'WMS Network Repair' in HTML
    assert 'id="wmsRepairAcceptBtn"' in HTML
    assert 'id="wmsRepairRejectBtn"' in HTML
    assert 'id="wmsRepairAcceptAllBtn"' in HTML
    assert 'id="wmsRepairPrevBtn"' in HTML
    assert 'id="wmsRepairNextBtn"' in HTML
    assert 'function updateWmsRepairPanel' in HTML


def test_wmsdiag_boot_opens_right_panel_and_autoloads_diagnostic():
    assert "params.get('wmsdiag')==='1'" in HTML
    assert "classList.remove('hideRight')" in HTML
    assert "$('wmsRepairPanel')?.classList.add('show')" in HTML
    assert 'setTimeout(loadWmsCoverageDiagnostic,250)' in HTML


def test_wms_repair_panel_reports_issue_and_bridge_safety():
    assert 'blocked by network topology' in HTML
    assert 'affected rack / aisle group(s)' in HTML
    assert 'Suggested bridge gap' in HTML
    assert 'bridgeSafety(x)' in HTML
    assert 'AUTO-SAFE' in HTML
