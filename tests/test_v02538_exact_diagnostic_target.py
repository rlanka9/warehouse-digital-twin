from pathlib import Path

HTML = Path(__file__).parents[1] / "studio/static/travel_path_designer.html"

def test_component_diagnostic_uses_target_path_field():
    s = HTML.read_text(encoding="utf-8")
    assert "targetPath:best?.targetPath" in s
    assert "best.targetPath?.name||best.targetPath?.id" in s
    assert "targetPath:best?.path,paths" not in s

def test_inspector_shows_explicit_connection_endpoints():
    s = HTML.read_text(encoding="utf-8")
    assert "Connect from:" in s
    assert "Connect to:" in s
    assert "sourcePath:best?.sourcePath" in s
    assert "sourceEnd:best?.sourceEnd" in s

def test_analysis_clears_stale_manual_connect_state():
    s = HTML.read_text(encoding="utf-8")
    start = s.index("async function analyzeNetworkDiagnostics()")
    body = s[start:start+1200]
    assert "endpointConnectMode=false" in body
    assert "manualTargetPath=null" in body
    assert "setManualConnectPhase('idle')" in body
    assert "Network diagnostics" in body
