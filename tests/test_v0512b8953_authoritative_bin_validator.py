from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT/'studio'/'static'/'travel_path_designer.html').read_text(encoding='utf-8')

def test_authoritative_mapping_metrics_are_distinct_from_name_overrides():
    assert 'function isAuthoritativeBin' in HTML
    assert 'WMS/SAP Mapped' in HTML
    assert 'Spatial Bins' in HTML
    assert 'Validated' in HTML
    assert 'nameOverrides' in HTML
    assert 'mapped to business/SAP names' not in HTML

def test_validator_v2_classifies_unmapped_and_mismatch_separately():
    assert "designer-bin-validation-v2" in HTML
    assert "status=unmapped.length?'UNMAPPED':errors.length?'MISMATCH'" in HTML
    assert 'unmapped_reasons' in HTML
    assert 'MISMATCH/UNMAPPED' in HTML

def test_unmatched_import_rows_are_preserved_for_validation():
    assert 'unmatched_rows:unmatched' in HTML
    assert 'Import row did not match a physical rack/bay/level' in HTML

def test_exact_bin_search_auto_selects_mapping():
    assert 'setTimeout(()=>selectValidatedBin(exact.bin_name),0)' in HTML
    assert 'No authoritative WMS/SAP mapping matches this filter.' in HTML
