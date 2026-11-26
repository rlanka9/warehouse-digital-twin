from pathlib import Path
HTML = (Path(__file__).parents[1] / 'studio' / 'static' / 'unified_studio.html').read_text()
def test_reset_is_python_hard_reset():
    assert 'async function hardReset()' in HTML
    assert "document.getElementById('reset').onclick=hardReset" in HTML
    assert 'P.manualTasks=[]' in HTML
    assert 'P.t=0' in HTML
    assert 'P.last=0' in HTML
    assert "READY · RESET @ 00:00:00" in HTML
