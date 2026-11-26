from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HTML=(ROOT/'studio/static/travel_path_designer.html').read_text(encoding='utf-8')


def test_assisted_repair_controls_present():
    assert 'Accept All Safe Bridges' in HTML
    assert 'function bridgeSafety' in HTML
    assert 'function acceptBridgeIssue' in HTML
    assert 'function rejectBridgeIssue' in HTML
    assert 'network_role:\'repair_bridge\'' in HTML


def test_assisted_repair_safety_rules_and_persistence():
    assert "gapFt<=10" in HTML
    assert "crosses a wall" in HTML
    assert "no-connect point" in HTML
    assert 'assisted_network_repairs' in HTML
    assert "status:'accepted'" in HTML
    assert "status:'rejected'" in HTML
