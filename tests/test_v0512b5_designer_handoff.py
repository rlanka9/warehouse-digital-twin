from warehouse_des.layout_mapping import build_designer_handoff


def sample_master():
    return {
        'warehouse':'PA2',
        'storage_profiles':{
            'BIN_PREFIX|W|400':{
                'selector':{'zone_strategy':'BIN_PREFIX','zone':'W','storage_type':'400'},
                'rack_type':'PALLET','rack_depth_ft':3.5,'bay_pitch_ft':4,'aisle_width_ft':12,'service_mode':'FORKLIFT'
            }
        },
        'layout_mapping':{
            'physical_aisles':[
                {'physical_aisle_id':'PA::W::400::001','name':'W Aisle 01','start':{'x':100,'y':100},'end':{'x':100,'y':300},'capacity':1,'passing_allowed':False,'service_mode':'FORKLIFT','aisle_width_ft':12}
            ]
        },
        'locations':[
            {'location_id':'L1','warehouse_number':'PA2','storage_type':'400','bin_name':'W010101','logical_structure':{'aisle':1,'bay':1,'level':1,'side':'RIGHT'},'physical_geometry':{'x':112,'y':100,'z':0},'operational_access':{'x':100,'y':100,'access_node_id':'ACCESS::L1','physical_aisle_id':'PA::W::400::001'},'mapping':{'physical_aisle_id':'PA::W::400::001','hierarchy_selector':{'zone_strategy':'BIN_PREFIX','zone':'W','storage_type':'400','aisle':1}}},
            {'location_id':'L2','warehouse_number':'PA2','storage_type':'400','bin_name':'W010201','logical_structure':{'aisle':1,'bay':2,'level':1,'side':'RIGHT'},'physical_geometry':{'x':112,'y':300,'z':0},'operational_access':{'x':100,'y':300,'access_node_id':'ACCESS::L2','physical_aisle_id':'PA::W::400::001'},'mapping':{'physical_aisle_id':'PA::W::400::001','hierarchy_selector':{'zone_strategy':'BIN_PREFIX','zone':'W','storage_type':'400','aisle':1}}},
        ]
    }


def test_designer_handoff_preserves_independent_aisle_and_bins():
    h=build_designer_handoff(sample_master())
    assert h['schema']=='spatial-master-designer-handoff-v1'
    assert h['summary']=={'physical_aisles':1,'rack_faces':1,'bins':2}
    assert h['paths'][0]['physical_aisle_id']=='PA::W::400::001'
    assert h['traffic_controls'][0]['capacity']==1
    rf=h['rack_faces'][0]
    assert rf['physical_profile']['rack_depth_ft']==3.5
    assert 'storage_type' not in rf
    assert rf['storage_type_composition']==[{'storage_type':'400','bin_count':2}]
    assert [b['bin_name'] for b in rf['bins']]==['W010101','W010201']
