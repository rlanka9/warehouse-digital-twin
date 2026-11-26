from pathlib import Path

HTML = Path('studio/static/travel_path_designer.html').read_text(encoding='utf-8')


def test_build_version_and_topology_normalization_present():
    assert 'v51.2B.8.9.34' in HTML
    assert 'AUTO_TOPOLOGY_JOIN_TOLERANCE_FT=10' in HTML
    assert 'function topologyJoinCandidates' in HTML
    assert 'function topologyBridgeBlocked' in HTML
    assert 'function isAutoTopologyAisle' in HTML


def test_only_aisle_like_sources_auto_join_and_targets_avoid_other_aisles():
    assert "p.network_role==='aisle'||!!p.physical_aisle_id" in HTML
    assert "['aisle','repair_bridge'].includes(target.network_role||'normal')" in HTML
    assert 'sharedModes(sourcePath,target)' in HTML


def test_auto_join_respects_barriers_and_no_connect_markers():
    assert "return 'WALL'" in HTML
    assert "return 'NO_CONNECT'" in HTML
    assert 'segmentsIntersectInclusive(a,b,w.a,w.b)' in HTML
    assert 'pointSegmentDistance(q,a,b)<2' in HTML


def test_graph_exports_normalization_audit_and_edges():
    assert 'topology_normalized:true' in HTML
    assert "path_id:`TOPOLOGY:${j.source_path_id}:${j.target_path_id}:${j.source_endpoint_index}`" in HTML
    assert 'topology_normalization:{enabled:true' in HTML
    assert 'join_count:topologyNormalizations.length' in HTML
    assert 'topology joins: ${g.topology_normalization?.join_count||0}' in HTML
