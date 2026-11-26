from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / 'studio' / 'static' / 'travel_path_designer.html').read_text(encoding='utf-8')

def test_bin_validator_ui_and_gate_present():
    assert 'Bin Validator' in HTML
    assert 'Validate All Bins' in HTML
    assert 'designer-bin-validation-v2' in HTML
    assert 'Bin Validation is blocked' in HTML
    assert 'bin_validation_summary' in HTML

def test_bin_validator_checks_identity_and_access_node():
    assert 'Duplicate WMS bin name maps' in HTML
    assert 'No authoritative access_node_id stored on WMS bin' in HTML
    assert 'Access node' in HTML and 'is shared by multiple WMS bins' in HTML
    assert 'conflicts with physical aisle' in HTML
    assert 'WMS bay ${b.wms_bay} → physical bay ${b.bay}' in HTML

def test_bin_validator_supports_search_focus_and_export():
    assert 'binValidatorSearch' in HTML
    assert 'selectValidatedBin' in HTML
    assert 'binValidationOverlay' in HTML
    assert "'_bin_validation.csv'" in HTML
