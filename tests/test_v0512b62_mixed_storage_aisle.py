from warehouse_des.layout_mapping import build_aisle_modules, module_anchor, apply_layout_mapping, build_designer_handoff
from warehouse_des.spatial_master import apply_storage_profile


def master():
    locs=[]
    # Same physical/WMS aisle, mixed storage types.
    for st, bays in [('400',[1,2]),('410',[3,4])]:
        for bay in bays:
            for lvl in [1,2]:
                locs.append({
                    'location_id':f'L-{st}-{bay}-{lvl}', 'warehouse_number':'PA2',
                    'storage_type':st, 'bin_name':f'E01{bay:02d}{lvl:02d}',
                    'zone_candidates':{'BIN_PREFIX':'E'},
                    'logical_structure':{'aisle':1,'bay':bay,'level':lvl,'side':'UNRESOLVED'},
                })
    return {'locations':locs,'storage_profiles':{}}


def test_aisle_build_does_not_require_storage_type_and_keeps_mixed_bins():
    m=master()
    d=build_aisle_modules(m,{'zone_strategy':'BIN_PREFIX','zone':'E'},'INDIVIDUAL')
    assert len(d['modules']) == 1
    mod=d['modules'][0]
    assert mod['primary_wms_aisle'] == 1
    assert mod['bin_count'] == 8
    assert [x['storage_type'] for x in mod['storage_type_composition']] == ['400','410']
    assert mod['storage_type'] == 'MIXED'


def test_storage_type_remains_bin_attribute_and_does_not_split_physical_racks():
    m=master()
    mod=build_aisle_modules(m,{'zone_strategy':'BIN_PREFIX','zone':'E'},'INDIVIDUAL')['modules'][0]
    anchor=module_anchor(mod,{'x':100,'y':100},{'x':100,'y':300},confirmed=True)
    mapped=apply_layout_mapping(m,[anchor])
    handoff=build_designer_handoff(mapped)
    # One physical rack face per aisle side, regardless of storage-type mix.
    assert len(handoff['rack_faces']) == 2
    all_bins=[b for rf in handoff['rack_faces'] for b in rf['bins']]
    assert {str(b['storage_type']) for b in all_bins} == {'400','410'}
    assert all('storage_type' not in rf for rf in handoff['rack_faces'])
    assert all('storage_type_composition' in rf for rf in handoff['rack_faces'])
