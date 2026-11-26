from warehouse_des.designer import designer_graph_to_physical


def test_mixed_legacy_groups_collapse_to_one_physical_aisle_lock():
    graph={
        "nodes":[
            {"id":"MOUTH","x_ft":0,"y_ft":0},
            {"id":"MID","x_ft":20,"y_ft":0},
            {"id":"RACK","type":"rack_access","x_ft":25,"y_ft":0},
        ],
        "edges":[
            {"id":"PATH","from":"MOUTH","to":"MID","length_ft":20,"modes":["forklift"],
             "physical_aisle_id":"PA::P::A05","control_group":"OLD-CONTROL-ID"},
            {"id":"SPUR","from":"MID","to":"RACK","length_ft":5,"modes":["forklift"],
             "physical_aisle_id":"PA::P::A05"},
        ],
        "traffic_controls":[
            {"id":"CTRL::PA05","enabled":True,"capacity":1,"physical_aisle_id":"PA::P::A05",
             "x_ft":0,"y_ft":-2,"width_ft":30,"height_ft":4}
        ]
    }
    physical=designer_graph_to_physical(graph,"PA2")
    assert {e["control_group"] for e in physical["edges"]} == {"AISLE::PA::P::A05"}
    assert {e["control_capacity"] for e in physical["edges"]} == {1}


def test_geometry_recovered_edge_inherits_control_physical_aisle_id():
    graph={
        "nodes":[{"id":"A","x_ft":0,"y_ft":0},{"id":"B","x_ft":10,"y_ft":0}],
        "edges":[{"id":"E","from":"A","to":"B","length_ft":10,"modes":["forklift"]}],
        "traffic_controls":[{
            "id":"CTRL-X","enabled":True,"capacity":1,"physical_aisle_id":"PA::X::A01",
            "x_ft":-1,"y_ft":-1,"width_ft":12,"height_ft":2
        }]
    }
    edge=designer_graph_to_physical(graph,"WH")["edges"][0]
    assert edge["physical_aisle_id"] == "PA::X::A01"
    assert edge["control_group"] == "AISLE::PA::X::A01"
