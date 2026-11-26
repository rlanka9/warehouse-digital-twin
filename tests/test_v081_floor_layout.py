from warehouse_des.physical.network import WarehouseNetwork, Node, Edge
from warehouse_des.physical.route_geometry import DerivedWarehouseGeometry

def make_net():
    n=WarehouseNetwork()
    rows=[
        Node('BIN::PA2::400::W010101','bin',x=0,y=0,zone='W',metadata={'zone':'W','aisle':'1','storage_bin':'W010101'}),
        Node('BIN::PA2::400::W010201','bin',x=0,y=100,zone='W',metadata={'zone':'W','aisle':'1','storage_bin':'W010201'}),
        Node('BIN::PA2::400::W020101','bin',x=50,y=0,zone='W',metadata={'zone':'W','aisle':'2','storage_bin':'W020101'}),
        Node('BIN::PA2::400::W020201','bin',x=50,y=100,zone='W',metadata={'zone':'W','aisle':'2','storage_bin':'W020201'}),
        Node('BIN::PA2::100::W00GRSTAGE','bin',x=-30,y=-20,zone='W',metadata={'zone':'W','storage_bin':'W00GRSTAGE'}),
        Node('SHIPPING::PA2','shipping',x=80,y=-20,zone='W',metadata={}),
    ]
    for x in rows:
        n.nodes[x.id]=x;n._index_aliases(x)
    n.logical_anchors={'SHIPPING':'SHIPPING::PA2','STAGE':'SHIPPING::PA2','DISPATCH':'SHIPPING::PA2'}
    return n

def test_floor_layout_has_zones_racks_cross_aisles_and_service_area():
    lay=DerivedWarehouseGeometry(make_net()).layout()
    assert lay['mode']=='derived_wms_floor'
    assert lay['zones'] and lay['rack_blocks'] and lay['cross_aisles']
    assert any(x['kind']=='receiving' for x in lay['service_areas'])
    assert any(x['name']=='SHIPPING' for x in lay['anchors'])
