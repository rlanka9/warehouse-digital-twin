from warehouse_des.layout_mapping import build_designer_project


def sample_master():
    return {
        'warehouse_number':'PA2','version':'0.1',
        'spatial_calibration':{'feet_per_px':0.5},
        'layout_mapping':{
            'physical_aisles':[{
                'physical_aisle_id':'PA::E::A01','name':'E A01','start':{'x':100,'y':50},'end':{'x':100,'y':250},
                'capacity':1,'passing_allowed':False,'service_mode':'FORKLIFT','aisle_width_ft':12,
                'rack_depth_ft':3.5,'bay_pitch_ft':4,'level_height_ft':4,'rack_type':'Rack'
            }],
            'anchors':[]
        },
        'locations':[{
            'location_id':'PA2:500:E010101','bin_name':'E010101','warehouse_number':'PA2','storage_type':'500',
            'logical_structure':{'zone':'E','aisle':1,'bay':1,'level':1,'side':'LEFT'},
            'physical_geometry':{'x':84.5,'y':50,'z':0},
            'operational_access':{'x':100,'y':50,'physical_aisle_id':'PA::E::A01','access_node_id':'A1'},
            'mapping':{'physical_aisle_id':'PA::E::A01'}
        }]
    }

def test_designer_project_uses_supplied_spatial_scale():
    p=build_designer_project(sample_master(), feet_per_px=0.5, canvas_width_px=1000, canvas_height_px=600)
    c=p['warehouses'][0]['layout']['canvas']
    assert c['feet_per_px']==0.5
    assert c['width_ft']==500
