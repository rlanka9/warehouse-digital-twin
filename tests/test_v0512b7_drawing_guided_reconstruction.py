from warehouse_des.layout_evidence import reconcile_layout_aisles, build_drawing_guided_aisle_plan


def modules():
    return [
        {'module_id':'AM::E::001','name':'E WMS Aisle 01','primary_wms_aisle':1,'wms_aisles':[1]},
        {'module_id':'AM::E::002','name':'E WMS Aisle 02','primary_wms_aisle':2,'wms_aisles':[2]},
        {'module_id':'AM::E::003','name':'E WMS Aisle 03','primary_wms_aisle':3,'wms_aisles':[3]},
    ]


def test_drawing_guided_vertical_aisles_and_order():
    detections=[
        {'text':'3','aisle':3,'confidence':95,'center':{'x':100,'y':20}},
        {'text':'2','aisle':2,'confidence':95,'center':{'x':200,'y':20}},
        {'text':'1','aisle':1,'confidence':95,'center':{'x':300,'y':20}},
    ]
    rec=reconcile_layout_aisles(detections,[1,2,3],zone='E')
    plan=build_drawing_guided_aisle_plan(rec,modules(),{'x1':50,'y1':10,'x2':350,'y2':410})
    assert plan['aisle_orientation']=='VERTICAL'
    assert plan['drawing_order']==[3,2,1]
    assert plan['numeric_direction']=='DESCENDING'
    s={x['wms_aisle']:x for x in plan['suggestions']}
    assert s[2]['suggested_start']['x']==200
    assert s[2]['suggested_end']['x']==200
    assert s[2]['placement_status']=='SUGGESTED'


def test_without_region_order_is_preserved_but_geometry_not_committed():
    detections=[
        {'text':'1','aisle':1,'confidence':95,'center':{'x':10,'y':10}},
        {'text':'2','aisle':2,'confidence':95,'center':{'x':20,'y':10}},
    ]
    rec=reconcile_layout_aisles(detections,[1,2],zone='W')
    plan=build_drawing_guided_aisle_plan(rec,modules()[:2],None)
    assert plan['drawing_order']==[1,2]
    assert plan['suggestions'][0]['placement_status']=='ORDER_ONLY'
    assert plan['suggestions'][0]['suggested_start'] is None
