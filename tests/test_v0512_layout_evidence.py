from warehouse_des.layout_evidence import reconcile_layout_aisles, _parse_aisle_token


def test_parse_common_aisle_tokens():
    assert _parse_aisle_token('1') == 1
    assert _parse_aisle_token('01') == 1
    assert _parse_aisle_token('A01') == 1
    assert _parse_aisle_token('AISLE-12') == 12
    assert _parse_aisle_token('50 ft') is None


def test_reconcile_drawing_labels_to_wms_aisles_preserves_ambiguity():
    detections = [
        {'text':'01','aisle':1,'confidence':93,'center':{'x':10,'y':10}},
        {'text':'02','aisle':2,'confidence':91,'center':{'x':20,'y':10}},
        {'text':'02','aisle':2,'confidence':86,'center':{'x':220,'y':10}},
        {'text':'09','aisle':9,'confidence':88,'center':{'x':90,'y':10}},
    ]
    out = reconcile_layout_aisles(detections, [1,2,3], zone='E')
    by = {x['wms_aisle']: x for x in out['matches']}
    assert by[1]['status'] == 'MATCHED'
    assert by[2]['status'] == 'AMBIGUOUS'
    assert by[3]['status'] == 'NOT_FOUND'
    assert out['matched_count'] == 2
    assert out['ambiguous_count'] == 1
    assert len(out['unmatched_drawing_labels']) == 1
