from pathlib import Path

HTML = Path(__file__).resolve().parents[1] / 'studio' / 'static' / 'spatial_master.html'

def test_ui_advertises_aisle_first_hierarchy():
    text = HTML.read_text(encoding='utf-8')
    assert 'WMS Aisle → Position → Level → Bin' in text
    assert 'Storage Type is composition metadata' in text

def test_ui_contains_explicit_aisle_selector_and_runtime_panel_fix():
    text = HTML.read_text(encoding='utf-8')
    assert 'id="aisleBuildSelect"' in text
    assert "parentElement===$('blockPanel')" in text
