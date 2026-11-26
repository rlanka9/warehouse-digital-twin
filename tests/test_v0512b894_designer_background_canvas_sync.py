from pathlib import Path


def test_designer_background_tracks_imported_canvas_dimensions():
    html = (Path(__file__).resolve().parents[1] / 'studio' / 'static' / 'travel_path_designer.html').read_text()
    assert "Number(model.canvas.width_px)||1000" in html
    assert "Number(model.canvas.height_px)||650" in html
    assert "bg.setAttribute('width',String(cw))" in html
    assert "bg.setAttribute('height',String(ch))" in html
    assert "bg.setAttribute('preserveAspectRatio','none')" in html


def test_zoom100_uses_model_canvas_not_hardcoded_canvas():
    html = (Path(__file__).resolve().parents[1] / 'studio' / 'static' / 'travel_path_designer.html').read_text()
    line = next(x for x in html.splitlines() if x.startswith('function zoom100()'))
    assert 'model.canvas.width_px' in line
    assert 'model.canvas.height_px' in line
