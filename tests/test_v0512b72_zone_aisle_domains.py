from warehouse_des.spatial_master import build_layout_hierarchy
from warehouse_des.layout_evidence import reconcile_layout_aisles


def loc(zone, aisle, bay, level, st='400'):
    return {
        'storage_type': st,
        'bin_prefix': zone,
        'storage_section': '',
        'explicit_zone': '',
        'logical_structure': {'aisle': aisle, 'bay': bay, 'level': level},
    }


def test_zone_domains_preserve_exact_distinct_aisles_and_mixed_storage_types():
    master={'zone_inference': {'recommended_strategy':'BIN_PREFIX'}, 'locations':[
        loc('E',0,1,1,'400'), loc('E',2,1,1,'410'), loc('E',2,2,1,'500'), loc('E',7,1,1,'400'),
        loc('W',1,1,1,'400'), loc('W',3,1,1,'410'), loc('W',13,1,1,'410'),
    ]}
    h=build_layout_hierarchy(master,'BIN_PREFIX')
    domains={d['label']:d for d in h['aisle_domains']}
    assert domains['E']['aisle_values']==[0,2,7]
    assert domains['W']['aisle_values']==[1,3,13]
    # no min..max expansion
    assert 1 not in domains['E']['aisle_values']
    e2=next(a for a in domains['E']['aisles'] if a['aisle']==2)
    assert {x['storage_type'] for x in e2['storage_types']}=={'410','500'}


def test_no_zone_domain_works_without_zone_concept():
    master={'zone_inference': {'recommended_strategy':'NONE'}, 'locations':[
        loc('',1,1,1,'400'), loc('',4,1,1,'410')
    ]}
    h=build_layout_hierarchy(master,'NONE')
    assert h['zone_enabled'] is False
    assert len(h['aisle_domains'])==1
    assert h['aisle_domains'][0]['aisle_values']==[1,4]


def test_drawing_reconciliation_is_scoped_to_supplied_zone_aisle_set():
    detections=[
        {'text':'1','center':{'x':10,'y':5},'confidence':100},
        {'text':'2','center':{'x':20,'y':5},'confidence':100},
        {'text':'13','center':{'x':30,'y':5},'confidence':100},
    ]
    e=reconcile_layout_aisles(detections,[0,1,2],zone='E')
    w=reconcile_layout_aisles(detections,[1,2,13],zone='W')
    assert e['zone']=='E' and e['wms_aisles']==[0,1,2]
    assert e['not_found_count']==1
    assert w['zone']=='W' and w['matched_count']==3
