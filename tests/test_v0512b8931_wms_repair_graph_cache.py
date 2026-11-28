from pathlib import Path


def test_designer_declares_graph_cache_for_wms_repair_loader():
    html = Path('studio/static/travel_path_designer.html').read_text(encoding='utf-8')
    assert 'graphCache=null' in html
    graph = html.split("function graph(force=false){", 1)[1].split("return graphCache", 1)[0]
    assert "if(force||!graphCache)" in graph
    assert "graphCache=buildGraph()" in graph
    assert 'async function loadWmsCoverageDiagnostic()' in html
    assert "diagnosticCache=null;diagnosticsOn=true;let dx=diagnosticData(true)" in html
    assert 'graphCache=null' in html
