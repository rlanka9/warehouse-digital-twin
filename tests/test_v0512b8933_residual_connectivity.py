from pathlib import Path

HTML = Path('studio/static/travel_path_designer.html').read_text(encoding='utf-8')


def test_component_level_normalization_present():
    assert 'function addComponentTopologyNormalizations' in HTML
    assert 'component_normalized:true' in HTML
    assert 'pathIsNonAisleForklift' in HTML
    assert 'AUTO_TOPOLOGY_JOIN_TOLERANCE_FT' in HTML


def test_component_auto_join_targets_primary_non_aisle_network_only():
    assert "[...info[n.id].path_ids].some(pathIsNonAisleForklift)" in HTML
    assert "n.type==='intersection'" in HTML
    assert "info[n.id]?.modes.has('forklift')" in HTML


def test_component_auto_join_respects_barriers():
    assert 'topologyBridgeBlocked(nodePx(a),nodePx(b))' in HTML
    assert "if(blocked)continue" in HTML


def test_residual_classification_present():
    assert 'function residualConnectivityAnalysis' in HTML
    for reason in [
        'INDIRECT_CROSS_PATH_TOPOLOGY',
        'GAP_BEYOND_TOLERANCE',
        'BLOCKED_OR_NO_CONNECT',
        'TRUE_MISSING_CONNECTION',
        'DIRECTION_ONLY_REACHABILITY',
    ]:
        assert reason in HTML


def test_graph_exports_residual_connectivity_audit():
    assert 'component_join_count:componentTopologyNormalizations.length' in HTML
    assert 'residual_connectivity:residualConnectivity' in HTML
    assert 'residual_rack_access_locations' in HTML
    assert 'direction_only_rack_access_locations' in HTML
