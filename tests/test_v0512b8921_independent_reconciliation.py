from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_reconciliation_is_independent_two_file_utility():
    s=(ROOT/'studio/static/data_reconcile.html').read_text(encoding='utf-8')
    assert 'Warehouse_Spatial_Designer_Project.warehouse' in s
    assert 'WMS Transfer Orders' in s
    assert 'id="spatialFile"' in s
    assert 'id="wmFile"' in s
    assert 'Reconcile WMS TOs ↔ Spatial Bins' in s
    assert 'Generated Data' not in s
    assert 'Configure Real WMS Data' not in s
    assert 'Simulation Input' not in s
    assert '/api/data/sap/reconcile-context' in s

def test_data_hub_still_links_to_independent_reconciliation():
    s=(ROOT/'studio/static/padc_hub.html').read_text(encoding='utf-8')
    assert '7 · WMS ↔ Spatial Reconciliation' in s
    assert 'href="/data/reconcile"' in s
