from warehouse_des.layout_mapping import build_designer_project


def sample_master():
    locs=[]
    for side,bays in [('LEFT',[1,3]),('RIGHT',[2,4])]:
        for bay in bays:
            for level in [1,2]:
                x=90 if side=='LEFT' else 110
                y=20+bay*10
                locs.append({
                    'location_id':f'PA2:500:E01{bay:02d}{level:02d}', 'bin_name':f'E01{bay:02d}{level:02d}',
                    'warehouse_number':'PA2','storage_type':'500',
                    'logical_structure':{'zone':'E','aisle':1,'bay':bay,'level':level,'side':side},
                    'physical_geometry':{'x':x,'y':y,'z':(level-1)*4},
                    'operational_access':{'x':100,'y':y,'access_node_id':f'ACCESS:{bay}','physical_aisle_id':'PA::E::A01'},
                    'mapping':{'physical_aisle_id':'PA::E::A01','hierarchy_selector':{'zone':'E','aisle':1,'side':side,'filter_side':True}},
                })
    return {
        'version':'0.1-draft','warehouse':'PA2','locations':locs,
        'layout_mapping':{'physical_aisles':[{'physical_aisle_id':'PA::E::A01','name':'E A01','start':{'x':100,'y':20},'end':{'x':100,'y':70},'service_mode':'FORKLIFT','capacity':1,'passing_allowed':False,'aisle_width_ft':12}]},
        'storage_profiles':[]
    }


def test_compiles_native_designer_project_without_inventing_trunks():
    p=build_designer_project(sample_master(),feet_per_px=1,canvas_width_px=300,canvas_height_px=200)
    assert p['schema']=='warehouse-simulation-project-v1'
    w=p['warehouses'][0]
    assert w['layout']['version']=='warehouse-layout-v2.2'
    assert len(w['layout']['paths'])==1
    assert w['layout']['paths'][0]['network_role']=='aisle'
    assert len(w['layout']['traffic_controls'])==1
    assert len(w['layout']['racks'])==2
    assert not w['layout']['connectors']
    assert not w['layout']['stations']
    assert p['spatial_compilation']['summary']['bins']==8
    assert w['layout']['spatial_import']['network_status']=='AISLE_NETWORK_ONLY'


def test_compiled_racks_preserve_sparse_wms_bins():
    p=build_designer_project(sample_master())
    racks=p['warehouses'][0]['layout']['racks']
    assert all(r['sparse_bins'] for r in racks)
    assert sum(len(r['bins']) for r in racks)==8
    left=next(r for r in racks if 'LEFT' in r['name'])
    assert sorted({b['wms_bay'] for b in left['bins']})==[1,3]
    assert all(b['managed_by']=='SPATIAL_MASTER' for b in left['bins'])
    assert len(left['access_points'])==2


def test_storage_type_is_bin_metadata_not_rack_identity():
    m=sample_master()
    # Mix storage types within the same physical LEFT/RIGHT rack faces.
    for i,loc in enumerate(m['locations']):
        loc['storage_type'] = '500' if i % 2 == 0 else '520'
    p=build_designer_project(m)
    racks=p['warehouses'][0]['layout']['racks']
    assert len(racks)==2
    assert all('storage_type' not in r for r in racks)
    assert {b['storage_type'] for r in racks for b in r['bins']}=={'500','520'}
