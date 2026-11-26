from pathlib import Path

HTML = Path('studio/static/travel_path_designer.html').read_text(encoding='utf-8')


def test_geometry_aware_extension_constants_present():
    assert 'GEOMETRY_AWARE_EXTENSION_MAX_FT=30' in HTML
    assert 'GEOMETRY_AWARE_ALIGNMENT_COS=.70' in HTML
    assert 'GEOMETRY_AWARE_AMBIGUITY_RATIO=1.20' in HTML


def test_geometry_aware_extension_uses_aisle_endpoint_intent():
    assert 'function endpointIntentForNode' in HTML
    assert 'isAutoTopologyAisle(p)' in HTML
    assert 'source_endpoint_index:best.intent.endpointIndex' in HTML
    assert 'alignment_cos:+best.cos.toFixed(3)' in HTML


def test_geometry_aware_extension_respects_safety_gates():
    assert 'd>GEOMETRY_AWARE_EXTENSION_MAX_FT' in HTML
    assert 'cos<GEOMETRY_AWARE_ALIGNMENT_COS' in HTML
    assert 'topologyBridgeBlocked(nodePx(a),nodePx(b))' in HTML
    assert 'GEOMETRY_AWARE_AMBIGUITY_RATIO' in HTML


def test_geometry_aware_extension_targets_primary_non_aisle_network():
    assert '[...info[n.id].path_ids].some(pathIsNonAisleForklift)' in HTML
    assert 'target_path_name:\'Primary forklift network\'' in HTML
    assert 'geometry_aware_extended:true' in HTML


def test_graph_audits_geometry_extensions():
    assert 'geometry_extension_count:geometryAwareExtensions.length' in HTML
    assert 'geometry_extension_max_ft:GEOMETRY_AWARE_EXTENSION_MAX_FT' in HTML
    assert 'geometry_aware_extended:!!j.geometry_aware_extended' in HTML
    assert 'geometry extensions: ${g.topology_normalization?.geometry_extension_count||0}' in HTML


def test_visible_version_is_8934():
    assert 'v51.2B.8.9.34' in HTML
