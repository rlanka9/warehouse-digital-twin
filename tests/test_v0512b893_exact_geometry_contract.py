from warehouse_des.layout_mapping import apply_layout_mapping, build_designer_project


def sample_master():
    return {
        'warehouse_number':'PA2',
        'spatial_calibration':{'feet_per_px':0.5},
        'summary':{},
        'locations':[
            {'location_id':'L1','warehouse_number':'PA2','storage_type':'500','bin_name':'E010101','zone_candidates':{'BIN_PREFIX':'E'},'logical_structure':{'zone':'E','aisle':1,'bay':1,'level':1},'mapping':{'confidence':.9}},
            {'location_id':'L2','warehouse_number':'PA2','storage_type':'520','bin_name':'E010201','zone_candidates':{'BIN_PREFIX':'E'},'logical_structure':{'zone':'E','aisle':1,'bay':2,'level':1},'mapping':{'confidence':.9}},
            {'location_id':'L3','warehouse_number':'PA2','storage_type':'500','bin_name':'E010301','zone_candidates':{'BIN_PREFIX':'E'},'logical_structure':{'zone':'E','aisle':1,'bay':3,'level':1},'mapping':{'confidence':.9}},
            {'location_id':'L4','warehouse_number':'PA2','storage_type':'520','bin_name':'E010401','zone_candidates':{'BIN_PREFIX':'E'},'logical_structure':{'zone':'E','aisle':1,'bay':4,'level':1},'mapping':{'confidence':.9}},
        ],
        'storage_structures':[],
    }


def test_exact_spatial_rack_rect_is_persisted_and_reused_by_designer():
    m=sample_master()
    a={
        'anchor_id':'A1','physical_aisle_id':'PA::E::A01','physical_aisle_name':'E01',
        'selectors':[
            {'zone_strategy':'BIN_PREFIX','zone':'E','aisle':1,'side':'LEFT','filter_side':True,'target_id':'LEFT'},
            {'zone_strategy':'BIN_PREFIX','zone':'E','aisle':1,'side':'RIGHT','filter_side':True,'target_id':'RIGHT'},
        ],
        'start':{'x':100,'y':100},'end':{'x':100,'y':300},'rack_face_offset':15,
        'rack_depth_ft':4,'bay_pitch_ft':4,'level_height':4,'aisle_width_ft':12,
        'coordinate_space':'LAYOUT_IMAGE_PX','units':'px','service_mode':'FORKLIFT'
    }
    # Add side semantics as the confirmed bin rule would have done.
    m['locations'][0]['logical_structure']['side']='LEFT';m['locations'][2]['logical_structure']['side']='LEFT'
    m['locations'][1]['logical_structure']['side']='RIGHT';m['locations'][3]['logical_structure']['side']='RIGHT'
    out=apply_layout_mapping(m,[a])
    pa=out['layout_mapping']['physical_aisles'][0]
    assert len(pa['rack_face_geometry'])==2
    left=next(x for x in pa['rack_face_geometry'] if x['side']=='LEFT')
    # 4 ft depth at .5 ft/px = 8 px, exact aisle length = 200 px.
    assert left['w']==8.0 and left['h']==200.0
    p=build_designer_project(out,feet_per_px=0.5,canvas_width_px=500,canvas_height_px=400)
    racks=p['warehouses'][0]['layout']['racks']
    lr=next(r for r in racks if r['name'].endswith('LEFT'))
    assert (lr['x'],lr['y'],lr['w'],lr['h'])==(left['x'],left['y'],left['w'],left['h'])
