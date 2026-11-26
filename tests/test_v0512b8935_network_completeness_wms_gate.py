from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DESIGNER=(ROOT/'studio/static/travel_path_designer.html').read_text(encoding='utf-8')
SIM=(ROOT/'studio/static/network_simulation.html').read_text(encoding='utf-8')
APP=(ROOT/'studio/app.py').read_text(encoding='utf-8')


def test_visible_version_and_strict_physical_network_gate():
    assert 'data-build-version' in DESIGNER
    assert 'BLOCKED · NETWORK REPAIR REQUIRED' in DESIGNER
    assert 'NETWORK COMPLETE · READY TO APPLY' in DESIGNER
    assert 'rack access location(s) remain outside the primary forklift network' in DESIGNER
    assert "mode:'complete_network_required'" in DESIGNER


def test_wms_source_workload_is_preserved_and_revalidated_on_apply():
    assert 'LATEST_WMS_WORKLOAD_SOURCE' in APP
    assert 'def _revalidate_wms_source_for_package' in APP
    assert 'source_workload' in APP
    assert 'network_ready' in APP
    assert 'network_coverage_pct' in APP
    assert 'wms_network_ready' in APP


def test_real_wms_des_is_blocked_until_network_coverage_is_complete():
    assert "di.network_ready===false" in SIM
    assert 'NETWORK REPAIR REQUIRED' in SIM
    assert 'WMS network coverage is below 100%' in SIM
    assert 'Repair and re-apply the warehouse first.' in SIM
