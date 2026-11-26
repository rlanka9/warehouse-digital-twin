from pathlib import Path

HTML = Path(__file__).parents[1] / 'studio' / 'static' / 'travel_path_designer.html'

def test_diagnostic_cache_contains_bad_control_ids():
    s=HTML.read_text()
    assert 'badControlIds:new Set(r.badControlObjects.map(c=>c.id))' in s

def test_next_issue_auto_enables_diagnostics():
    s=HTML.read_text()
    assert 'function ensureDiagnostics()' in s
    assert 'function nextDiagnosticIssue(){showDiagnosticIssue(1)}' in s
    assert 'diagnosticsOn=true' in s

def test_analyze_network_is_single_diagnostic_entry_point():
    s=HTML.read_text()
    assert 'id="validateBtn">Analyze Network</button>' in s
    assert 'async function analyzeNetworkDiagnostics()' in s
    assert "$('validateBtn').onclick=analyzeNetworkDiagnostics" in s
    assert "btn.textContent='Analyzing network…'" in s

def test_previous_next_auto_analyze_when_cache_missing():
    s=HTML.read_text()
    assert 'id="prevIssueBtn"' in s
    assert "$('prevIssueBtn').onclick=()=>{if(!diagnosticCache)return analyzeNetworkDiagnostics();previousDiagnosticIssue()}" in s
    assert "$('nextIssueBtn').onclick=()=>{if(!diagnosticCache)return analyzeNetworkDiagnostics();nextDiagnosticIssue()}" in s
