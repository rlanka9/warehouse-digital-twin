from pathlib import Path

HTML = (Path(__file__).parents[1] / "studio" / "static" / "travel_path_designer.html").read_text()

def test_bin_validator_has_safe_html_helper_and_visual_highlight_path():
    assert "function safe(v)" in HTML
    assert "function selectValidatedBin(name)" in HTML
    assert "binValidationOverlay" in HTML
    assert "binMarkerLine" in HTML
    assert "binMarkerText" in HTML
    assert "fitBounds(" in HTML

def test_exact_bin_search_auto_selects_and_highlights():
    assert "wmNorm(x.bin_name)===q" in HTML
    assert "setTimeout(()=>selectValidatedBin(exact.bin_name),0)" in HTML
    assert "binValidationSelected=exact.bin_name" in HTML
