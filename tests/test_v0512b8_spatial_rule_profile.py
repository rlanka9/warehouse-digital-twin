from warehouse_des.spatial_master import infer_spatial_master
from warehouse_des.spatial_rules import propose_spatial_rule_profile, apply_spatial_rule_profile, classify_spatial_exception


def _rows():
    rows=[]
    # normal zone W aisles 01..03
    for aisle in (1,2,3):
        for pos in (1,2,3,4):
            for level in (1,2,3):
                rows.append({'LGNUM':'PA2','LGTYP':'500','LGPLA':f'W{aisle:02d}{pos:02d}{level:02d}'})
    # outlier logical aisle
    rows.append({'LGNUM':'PA2','LGTYP':'500','LGPLA':'W990101'})
    # suffix remains parseable
    rows.append({'LGNUM':'PA2','LGTYP':'500','LGPLA':'W010102A'})
    # nonstandard location
    rows.append({'LGNUM':'PA2','LGTYP':'916','LGPLA':'COFFINSTG'})
    return rows


def test_rule_profile_proposal_and_deterministic_apply():
    master=infer_spatial_master(_rows())
    profile=propose_spatial_rule_profile(
        master,
        'Bin format is Zone + 2-digit Aisle + 2-digit Position + 2-digit Level. Odd positions are left and even positions are right.',
        'TE Standard',
    )
    g=profile['location_grammar']
    assert g['aisle']['width']==2
    assert g['position']['width']==2
    assert g['level']['width']==2
    assert profile['side_rule']['odd']=='LEFT'
    assert profile['side_rule']['even']=='RIGHT'
    ids={x['exception_id'] for x in profile['exceptions']}
    assert 'AISLE:W:99' in ids
    assert 'LOCATION:COFFINSTG' in ids

    applied=apply_spatial_rule_profile(master, profile, confirmed=True)
    loc=next(x for x in applied['locations'] if x['bin_name']=='W010203')
    assert loc['logical_structure']['zone']=='W'
    assert loc['logical_structure']['aisle']==1
    assert loc['logical_structure']['bay']==2
    assert loc['logical_structure']['level']==3
    assert loc['logical_structure']['side']=='RIGHT'
    suff=next(x for x in applied['locations'] if x['bin_name']=='W010102A')
    assert suff['logical_structure']['suffix']=='A'
    assert applied['spatial_rule_profile']['status']=='CONFIRMED'


def test_exception_classification_is_persisted():
    master=infer_spatial_master(_rows())
    profile=propose_spatial_rule_profile(master,'Odd positions left; even positions right.','TE Standard')
    updated=classify_spatial_exception(profile,'AISLE:W:99','PARTIALS','USER_PLACE','Special partials locations')
    ex=next(x for x in updated['exceptions'] if x['exception_id']=='AISLE:W:99')
    assert ex['classification']=='PARTIALS'
    assert ex['physical_behavior']=='USER_PLACE'
    assert ex['status']=='USER_CONFIRMED'
    assert 'AISLE:W:99' in updated['prompt_context']
