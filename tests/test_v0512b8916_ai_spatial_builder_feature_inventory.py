from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / 'studio/static/spatial_master.html').read_text(encoding='utf-8')
NAV = (ROOT / 'studio/static/app_nav.js').read_text(encoding='utf-8')


def test_top_nav_uses_ai_spatial_builder_name():
    assert "['AI Spatial Builder', '/spatial-master']" in NAV
    assert "['Spatial Build', '/spatial-master']" not in NAV


def test_ai_spatial_builder_core_workflow_features_are_preserved():
    required = [
        'AI-Assisted Spatial Master Builder',
        'Import WMS Bin Master',
        'Digest WMS Data',
        'Teach Spatial Rules',
        'Propose Rule Profile',
        'Confirm & Apply Rule Profile',
        'Reuse existing company rule profile',
        'Choose Layout Hierarchy',
        'Warehouse drawing / Designer background',
        'Calibrate Drawing Scale (2 points)',
        'Raw Layout Aisle Evidence',
        'Printed Aisle Sequence (recommended)',
        'Generate Virtual Bins for Pending Aisles',
        'Build / Open Designer Project',
        'Download Spatial Master JSON',
        'Download Mapping CSV',
        'End-to-End Product Flow',
    ]
    missing = [x for x in required if x not in HTML]
    assert not missing, f'Missing AI Spatial Builder features: {missing}'


def test_spatial_builder_keeps_server_side_designer_handoff_and_scale():
    assert '/api/spatial-master/designer-project/handoff' in HTML
    assert 'spatial_calibration' in HTML
    assert 'feet_per_px' in HTML
