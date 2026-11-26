from warehouse_des.layout_mapping import build_designer_project


def sample_master():
    locs=[]
    for side,bays in [('LEFT',[1]),('RIGHT',[2])]:
        for bay in bays:
            x=90 if side=='LEFT' else 110
            y=20+bay*10
            locs.append({
                'location_id':f'PA2:500:E01{bay:02d}01','bin_name':f'E01{bay:02d}01',
                'warehouse_number':'PA2','storage_type':'500',
                'logical_structure':{'zone':'E','aisle':1,'bay':bay,'level':1,'side':side},
                'physical_geometry':{'x':x,'y':y,'z':0},
                'operational_access':{'x':100,'y':y,'access_node_id':f'ACCESS:{bay}','physical_aisle_id':'PA::E::A01'},
                'mapping':{'physical_aisle_id':'PA::E::A01','hierarchy_selector':{'zone':'E','aisle':1,'side':side,'filter_side':True}},
            })
    return {
        'version':'0.1-draft','warehouse':'PA2','locations':locs,
        'layout_mapping':{'physical_aisles':[{'physical_aisle_id':'PA::E::A01','name':'E A01','start':{'x':100,'y':20},'end':{'x':100,'y':70},'service_mode':'FORKLIFT','capacity':1,'passing_allowed':False,'aisle_width_ft':12}]},
        'storage_profiles':[]
    }


def test_designer_project_preserves_spatial_builder_background():
    bg={'name':'PA2_layout.png','data_url':'data:image/png;base64,AAAA'}
    p=build_designer_project(sample_master(), canvas_width_px=1200, canvas_height_px=800, background=bg)
    layout=p['warehouses'][0]['layout']
    assert layout['background']==bg
    assert layout['canvas']['width_px']==1200
    assert layout['canvas']['height_px']==800
