from pathlib import Path

def test_live_view_has_active_area_and_trails():
    html=(Path(__file__).parents[1]/"studio"/"static"/"index.html").read_text()
    assert "Active area" in html
    assert "Full warehouse" in html
    assert "computeLiveBounds" in html
    assert "liveTrails" in html
