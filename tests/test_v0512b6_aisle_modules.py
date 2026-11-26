from warehouse_des.spatial_master import infer_spatial_master, apply_storage_profile
from warehouse_des.layout_mapping import build_aisle_modules, module_anchor, apply_layout_mapping


def master():
    rows=[]
    for aisle in (1,2,3,4):
        for bay in (1,2,3):
            for lvl in (1,2):
                rows.append({'LGNUM':'PA2','LGTYP':'410','LGPLA':f'E{aisle:02d}{bay:02d}{lvl:02d}'})
    m=infer_spatial_master(rows)
    sel={'zone_strategy':'BIN_PREFIX','zone':'E','storage_type':'410'}
    return apply_storage_profile(m,sel,{'preset':'CARTON_SHELVING','bay_pitch_ft':4,'rack_depth_ft':3.5,'level_height_ft':5,'aisle_width_ft':11,'service_mode':'FORKLIFT'}),sel


def test_build_modules_from_wms_hierarchy_and_profile():
    m,sel=master()
    d=build_aisle_modules(m,sel,'PAIRED','ODD_RIGHT_EVEN_LEFT')
    assert d['summary']['modules']==2
    assert d['summary']['rack_faces']==4
    mod=d['modules'][0]
    assert mod['face_count']==2
    assert mod['position_count']==3
    assert mod['level_count']==2
    assert mod['bin_count']==12
    assert mod['dimensions_ft']['length']==12
    assert mod['dimensions_ft']['height']==10
    assert {f['side'] for f in mod['faces']}=={'LEFT','RIGHT'}


def test_module_placement_expands_to_real_bins_and_independent_aisle():
    m,sel=master()
    mod=build_aisle_modules(m,sel,'PAIRED')['modules'][0]
    a=module_anchor(mod,{'x':100,'y':100},{'x':100,'y':300},confirmed=True)
    assert a['physical_aisle_id']==mod['physical_aisle_id']
    assert len(a['selectors'])==2
    out=apply_layout_mapping(m,[a])
    mapped=[x for x in out['locations'] if (x.get('operational_access') or {}).get('physical_aisle_id')==mod['physical_aisle_id']]
    assert len(mapped)==12
    assert {x['logical_structure']['side'] for x in mapped}=={'LEFT','RIGHT'}
    assert out['layout_mapping']['physical_aisles'][0]['capacity']==1
    assert out['layout_mapping']['physical_aisles'][0]['passing_allowed'] is False


def test_modules_expose_sorted_wms_aisles_and_lowest_primary_selection():
    m,sel=master()
    d=build_aisle_modules(m,sel,'PAIRED','ODD_RIGHT_EVEN_LEFT')
    assert [x['primary_wms_aisle'] for x in d['modules']] == [1,3]
    assert d['modules'][0]['wms_aisles'] == [1,2]
    assert d['modules'][1]['wms_aisles'] == [3,4]
    assert 'WMS Aisle 01' in d['modules'][0]['name']
