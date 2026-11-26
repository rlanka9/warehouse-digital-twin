from warehouse_des.physical.network import WarehouseNetwork, Node
from warehouse_des.physical.route_geometry import DerivedWarehouseGeometry
from pathlib import Path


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
        n.nodes[x.id]=x; n._index_aliases(x)
    n.logical_anchors={'SHIPPING':'SHIPPING::PA2','STAGE':'SHIPPING::PA2','DISPATCH':'SHIPPING::PA2'}
    return n


def test_floor_geometry_has_independent_bounds_and_counts():
    lay=DerivedWarehouseGeometry(make_net()).layout()
    assert lay['loaded'] is True
    assert lay['bounds'] is not None
    assert lay['counts']['aisles']==2
    assert lay['counts']['zones']==1
    assert lay['counts']['rack_blocks']==4
    assert lay['counts']['cross_aisles']==2
    assert lay['counts']['service_areas']>=1


def test_live_ui_defaults_to_floor_overview_and_reports_geometry_status():
    html=(Path(__file__).resolve().parents[1]/'studio'/'static'/'index.html').read_text(encoding='utf-8')
    assert '<option value="warehouse" selected>PA2 floor overview / Full warehouse</option>' in html
    assert 'Floor Geometry: not loaded' in html
    assert 'Floor Geometry: LOADED' in html
    assert 'floor_geometry_bounds' in html
