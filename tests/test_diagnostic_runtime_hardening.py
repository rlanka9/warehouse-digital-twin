from pathlib import Path

HTML = Path(__file__).parents[1] / 'studio' / 'static' / 'travel_path_designer.html'


def source():
    return HTML.read_text(encoding='utf-8')


def test_nearest_primary_connection_uses_returned_path_property():
    s = source()
    assert 'best.targetPath.name' not in s
    assert 'best.targetPath.id' not in s
    assert "best.path?.name||best.path?.id||'compatible primary path'" in s


def test_diagnostics_tolerate_unresolved_control_reference():
    s = source()
    assert "kind:'broken_reference'" in s
    assert 'Unresolved controlled-aisle reference' in s
    assert "c?.id||c?.control_id||null" in s
