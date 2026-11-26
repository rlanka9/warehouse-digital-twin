from warehouse_des.physical import WarehouseNetwork, DerivedWarehouseGeometry


def make_net():
    return WarehouseNetwork.from_dict({
        "nodes":[
            {"id":"SHIPPING::PA2","kind":"shipping","x":0,"y":0,"metadata":{"warehouse":"PA2"}},
            {"id":"BIN::PA2::400::W010101","kind":"bin","x":100,"y":10,"zone":"W","metadata":{"warehouse":"PA2","storage_type":"400","storage_bin":"W010101","zone":"W","aisle":"1"}},
            {"id":"BIN::PA2::400::W010151","kind":"bin","x":100,"y":50,"zone":"W","metadata":{"warehouse":"PA2","storage_type":"400","storage_bin":"W010151","zone":"W","aisle":"1"}},
            {"id":"BIN::PA2::400::W010201","kind":"bin","x":100,"y":90,"zone":"W","metadata":{"warehouse":"PA2","storage_type":"400","storage_bin":"W010201","zone":"W","aisle":"1"}},
            {"id":"BIN::PA2::400::W020101","kind":"bin","x":200,"y":10,"zone":"W","metadata":{"warehouse":"PA2","storage_type":"400","storage_bin":"W020101","zone":"W","aisle":"2"}},
            {"id":"BIN::PA2::400::W020151","kind":"bin","x":200,"y":50,"zone":"W","metadata":{"warehouse":"PA2","storage_type":"400","storage_bin":"W020151","zone":"W","aisle":"2"}},
            {"id":"BIN::PA2::400::W020201","kind":"bin","x":200,"y":90,"zone":"W","metadata":{"warehouse":"PA2","storage_type":"400","storage_bin":"W020201","zone":"W","aisle":"2"}},
        ],
        "edges":[
            {"id":"e1","a":"SHIPPING::PA2","b":"BIN::PA2::400::W010101","distance_ft":110},
            {"id":"e2","a":"SHIPPING::PA2","b":"BIN::PA2::400::W020101","distance_ft":210},
            {"id":"e3a","a":"BIN::PA2::400::W010101","b":"BIN::PA2::400::W010151","distance_ft":40},
            {"id":"e3b","a":"BIN::PA2::400::W010151","b":"BIN::PA2::400::W010201","distance_ft":40},
            {"id":"e4a","a":"BIN::PA2::400::W020101","b":"BIN::PA2::400::W020151","distance_ft":40},
            {"id":"e4b","a":"BIN::PA2::400::W020151","b":"BIN::PA2::400::W020201","distance_ft":40},
            {"id":"e5","a":"BIN::PA2::400::W010101","b":"BIN::PA2::400::W020101","distance_ft":100},
        ]
    })


def test_derived_aisles_and_cross_aisle_route():
    g=DerivedWarehouseGeometry(make_net())
    assert len(g.layout()["aisles"]) == 2
    pts=g.route_points("400/W010151","400/W020151")
    assert pts == [(100.0,50.0),(100.0,10.0),(200.0,10.0),(200.0,50.0)]


def test_shipping_to_bin_uses_aisle_endpoint():
    g=DerivedWarehouseGeometry(make_net())
    pts=g.route_points("SHIPPING","400/W020201")
    assert pts[0] == (0.0,0.0)
    assert pts[-1] == (200.0,90.0)
    assert (200.0,10.0) in pts


def test_tour_geometry_concatenates_legs():
    g=DerivedWarehouseGeometry(make_net())
    pts=g.tour_points(["SHIPPING","400/W010151","400/W020151","STAGE"])
    assert pts[0] == (0.0,0.0)
    assert pts[-1] == (0.0,0.0)
    assert (100.0,10.0) in pts and (200.0,10.0) in pts
    assert len(pts) >= 8
