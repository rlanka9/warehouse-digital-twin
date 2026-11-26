from warehouse_des.designer import designer_graph_to_physical


def test_collinear_split_rack_aisle_paths_share_one_control_group():
    graph={
        "nodes":[
            {"id":"N0","type":"intersection","x_ft":0,"y_ft":0},
            {"id":"N1","type":"intersection","x_ft":0,"y_ft":10},
            {"id":"N2","type":"intersection","x_ft":0,"y_ft":20},
            {"id":"R1","type":"rack_access","x_ft":1,"y_ft":5},
            {"id":"R2","type":"rack_access","x_ft":1,"y_ft":15},
        ],
        "edges":[
            {"id":"P1","from":"N0","to":"N1","path_id":"aisle_a","modes":["forklift"],"length_ft":10},
            {"id":"P1R","from":"N1","to":"N0","path_id":"aisle_a","modes":["forklift"],"length_ft":10},
            {"id":"S1","from":"N1","to":"R1","path_id":"aisle_a","access":True,"rack_id":"r1","modes":["forklift"],"length_ft":1},
            {"id":"P2","from":"N1","to":"N2","path_id":"aisle_b","modes":["forklift"],"length_ft":10},
            {"id":"P2R","from":"N2","to":"N1","path_id":"aisle_b","modes":["forklift"],"length_ft":10},
            {"id":"S2","from":"N2","to":"R2","path_id":"aisle_b","access":True,"rack_id":"r2","modes":["forklift"],"length_ft":1},
        ],
        "traffic_controls":[]
    }
    out=designer_graph_to_physical(graph,"WH")
    groups={e["control_group"] for e in out["edges"] if e["id"] in {"P1","P1R","S1","P2","P2R","S2"}}
    assert len(groups)==1
    group=next(iter(groups))
    assert group.startswith("AISLE::CORRIDOR::")
