from pathlib import Path


def test_designer_declares_graph_cache_for_wms_repair_loader():
    html = Path('studio/static/travel_path_designer.html').read_text(encoding='utf-8')
    assert 'graphCache=null' in html
    assert "function graph(force=false){if(force||!graphCache)graphCache=buildGraph();return graphCache}" in html
    assert 'async function loadWmsCoverageDiagnostic()' in html
    assert "diagnosticCache=null;diagnosticsOn=true;let dx=diagnosticData(true)" in html
    assert 'graphCache=null' in html
