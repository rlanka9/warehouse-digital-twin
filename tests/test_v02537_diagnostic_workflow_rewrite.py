from pathlib import Path
HTML = Path(__file__).parents[1] / 'studio' / 'static' / 'travel_path_designer.html'

def test_no_separate_show_diagnostics_button():
    s=HTML.read_text()
    assert 'id="diagBtn"' not in s

def test_diagnostic_error_is_visible():
    s=HTML.read_text()
    assert 'Diagnostic failed' in s
    assert 'Retry Network Analysis' in s

def test_analysis_yields_first_issue_automatically():
    s=HTML.read_text()
    assert 'if(d.issues.length)diagnosticIndex=0' in s
    assert 'updateDiagnosticStatus();render()' in s

def test_analysis_yields_to_browser_before_heavy_work():
    s=HTML.read_text()
    assert 'await new Promise(resolve=>setTimeout(resolve,30))' in s
