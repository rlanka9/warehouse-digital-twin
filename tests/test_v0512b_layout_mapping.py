from warehouse_des.spatial_master import infer_spatial_master
from warehouse_des.layout_mapping import apply_layout_mapping, validate_layout_anchors, spatial_mapping_rows


def sample_master():
    rows=[]
    for aisle in (1,2):
        for pos in (8,10,12):
            for level in (1,2):
                rows.append({"LGNUM":"PA2","LGTYP":"400","LGPLA":f"W{aisle:02d}{pos:02d}{level:02d}","X Coordinate":"0","Y Coordinate":"0"})
    return infer_spatial_master(rows)


def anchor():
    return [{
        "anchor_id":"C01",
        "structure_ids":["ST:PA2:400:A01","ST:PA2:400:A02"],
        "start":{"x":100,"y":200},"end":{"x":300,"y":200},
        "side_by_structure":{"ST:PA2:400:A01":"LEFT","ST:PA2:400:A02":"RIGHT"},
        "rack_face_offset":10,"level_height":4,"confirmed":True,
        "coordinate_space":"LAYOUT_IMAGE_PX","units":"px"
    }]


def test_anchor_validation_and_geometry_generation():
    m=sample_master()
    v=validate_layout_anchors(m,anchor())
    assert v["valid"] is True
    assert v["covered_structures"] == 2
    mapped=apply_layout_mapping(m,anchor())
    assert mapped["summary"]["geometry_mapped"] == 12
    a1=next(x for x in mapped["locations"] if x["bin_name"]=="W010801")
    a2=next(x for x in mapped["locations"] if x["bin_name"]=="W020801")
    assert a1["physical_geometry"]["x"] == 100
    assert a1["physical_geometry"]["y"] == 210
    assert a2["physical_geometry"]["y"] == 190
    assert a1["operational_access"]["x"] == 100
    assert a1["operational_access"]["y"] == 200
    assert a1["mapping"]["status"] == "USER_CONFIRMED"
    assert a1["operational_access"]["travel_edge_id"] is None


def test_mapping_export_has_identity_geometry_and_access():
    mapped=apply_layout_mapping(sample_master(),anchor())
    rows=spatial_mapping_rows(mapped)
    assert len(rows)==12
    assert {"location_id","bin_name","x","y","access_x","access_y","access_node_id","travel_edge_id"}.issubset(rows[0])


def test_invalid_anchor_does_not_fabricate_geometry():
    m=sample_master()
    bad=[{"anchor_id":"bad","structure_id":"ST:PA2:400:A99","start":{"x":1,"y":1},"end":{"x":2,"y":2}}]
    v=validate_layout_anchors(m,bad)
    assert v["valid"] is False


def test_hierarchy_selector_maps_only_selected_zone_type_aisle():
    rows=[]
    for prefix in ("W","E"):
        for aisle in (1,2):
            for pos in (8,10,12):
                for level in (1,2):
                    rows.append({"LGNUM":"PA2","LGTYP":"400","LGPLA":f"{prefix}{aisle:02d}{pos:02d}{level:02d}"})
    m=infer_spatial_master(rows)
    anchors=[{
        "anchor_id":"W-A01",
        "selectors":[{"zone_strategy":"BIN_PREFIX","zone":"W","storage_type":"400","aisle":1,"side":"LEFT","target_id":"W:400:A01"}],
        "start":{"x":100,"y":200},"end":{"x":300,"y":200},
        "rack_face_offset":10,"level_height":4,"confirmed":True,
        "coordinate_space":"LAYOUT_IMAGE_PX","units":"px"
    }]
    v=validate_layout_anchors(m,anchors)
    assert v["valid"] is True
    mapped=apply_layout_mapping(m,anchors)
    w1=[x for x in mapped["locations"] if x["bin_name"].startswith("W01")]
    e1=[x for x in mapped["locations"] if x["bin_name"].startswith("E01")]
    assert all(x["physical_geometry"]["x"] is not None for x in w1)
    assert all(x["physical_geometry"]["x"] is None for x in e1)
    assert all(x["logical_structure"]["side"] == "LEFT" for x in w1)


def test_zone_block_plan_and_generated_anchors():
    from warehouse_des.spatial_master import infer_spatial_master
    from warehouse_des.layout_mapping import build_zone_block_plan, generate_zone_block_anchors, apply_layout_mapping
    rows=[]
    # Four rack faces = two shared service aisles; each has two positions x two levels.
    for a in range(1,5):
        for p in (1,2):
            for l in (1,2):
                rows.append({"LGNUM":"PA2","LGTYP":"400","LGPLA":f"W{a:02d}{p:02d}{l:02d}"})
    master=infer_spatial_master(rows)
    sel={"zone_strategy":"BIN_PREFIX","zone":"W","storage_type":"400"}
    plan=build_zone_block_plan(master,sel,"PAIRED","ODD_RIGHT_EVEN_LEFT")
    assert plan["wms_aisle_count"] == 4
    assert plan["physical_corridor_count"] == 2
    assert plan["corridors"][0]["faces"] == [{"aisle":1,"side":"RIGHT"},{"aisle":2,"side":"LEFT"}]
    g=generate_zone_block_anchors(master,sel,{"x":10,"y":10},{"x":10,"y":100},{"x":50,"y":10},{"x":50,"y":100},aisle_model="PAIRED")
    assert len(g["anchors"]) == 2
    assert g["anchors"][0]["start"]["x"] == 10
    assert g["anchors"][1]["start"]["x"] == 50
    mapped=apply_layout_mapping(master,g["anchors"])
    assert mapped["summary"]["geometry_mapped"] == 16


def test_block_plan_exposes_aisle_drilldown_and_storage_profile():
    from warehouse_des.spatial_master import infer_spatial_master, apply_storage_profile
    from warehouse_des.layout_mapping import build_zone_block_plan
    rows=[]
    for a in (1,2,3):
        for p in (8,10,12):
            for l in (1,2):
                rows.append({"LGNUM":"PA2","LGTYP":"410","LGPLA":f"E{a:02d}{p:02d}{l:02d}"})
    master=infer_spatial_master(rows)
    sel={"zone_strategy":"BIN_PREFIX","zone":"E","storage_type":"410"}
    master=apply_storage_profile(master,sel,{"preset":"CARTON_SHELVING","bay_pitch_ft":3})
    plan=build_zone_block_plan(master,sel,"PAIRED","ODD_RIGHT_EVEN_LEFT")
    assert plan["wms_aisles"] == [1,2,3]
    assert len(plan["aisle_details"]) == 3
    assert plan["aisle_details"][0]["positions"] == [8,10,12]
    assert plan["aisle_details"][0]["levels"] == [1,2]
    assert plan["aisle_details"][0]["proposed_side"] == "RIGHT"
    assert plan["aisle_details"][2]["paired_with"] == []
    assert plan["storage_profile"]["preset"] == "CARTON_SHELVING"


def test_multi_aisle_generation_creates_independent_physical_aisles():
    from warehouse_des.layout_mapping import build_zone_block_plan, generate_zone_block_anchors, apply_layout_mapping
    rows=[]
    for a in range(1,5):
        for p in (1,2):
            for l in (1,2):
                rows.append({"LGNUM":"PA2","LGTYP":"400","LGPLA":f"W{a:02d}{p:02d}{l:02d}"})
    master=infer_spatial_master(rows)
    sel={"zone_strategy":"BIN_PREFIX","zone":"W","storage_type":"400"}
    plan=build_zone_block_plan(master,sel,"PAIRED","ODD_RIGHT_EVEN_LEFT")
    assert len(plan["corridors"]) == 2
    assert all(c["capacity"] == 1 for c in plan["corridors"])
    assert all(c["passing_allowed"] is False for c in plan["corridors"])
    g=generate_zone_block_anchors(master,sel,{"x":10,"y":10},{"x":10,"y":100},{"x":50,"y":10},{"x":50,"y":100},aisle_model="PAIRED")
    assert g["anchors"][0]["physical_aisle_id"] != g["anchors"][1]["physical_aisle_id"]
    assert all(a["aisle_capacity"] == 1 for a in g["anchors"])
    assert all(a["passing_allowed"] is False for a in g["anchors"])
    mapped=apply_layout_mapping(master,g["anchors"])
    aisles=mapped["layout_mapping"]["physical_aisles"]
    assert len(aisles) == 2
    assert len({a["physical_aisle_id"] for a in aisles}) == 2
    assert all(a["shared_lock_scope"] == "THIS_AISLE_ONLY" for a in aisles)
    bin_aisles={x["operational_access"]["physical_aisle_id"] for x in mapped["locations"]}
    assert bin_aisles == {a["physical_aisle_id"] for a in aisles}


def test_neighboring_aisles_do_not_share_operational_lock_id():
    from warehouse_des.layout_mapping import generate_zone_block_anchors, apply_layout_mapping
    rows=[]
    for a in (1,2,3,4):
        rows.append({"LGNUM":"PA2","LGTYP":"400","LGPLA":f"W{a:02d}0101"})
    master=infer_spatial_master(rows)
    sel={"zone_strategy":"BIN_PREFIX","zone":"W","storage_type":"400"}
    generated=generate_zone_block_anchors(master,sel,{"x":0,"y":0},{"x":0,"y":100},{"x":20,"y":0},{"x":20,"y":100},aisle_model="PAIRED")
    mapped=apply_layout_mapping(master,generated["anchors"])
    by_wms_aisle={}
    for loc in mapped["locations"]:
        by_wms_aisle.setdefault(loc["logical_structure"]["aisle"],loc["operational_access"]["physical_aisle_id"])
    assert by_wms_aisle[1] == by_wms_aisle[2]
    assert by_wms_aisle[3] == by_wms_aisle[4]
    assert by_wms_aisle[1] != by_wms_aisle[3]

def test_incremental_layout_generation_preserves_existing_aisles_and_adds_new_zone():
    rows=[]
    for prefix in ("E","P"):
        for aisle in (1,2):
            for pos in (1,2,3,4):
                for level in (1,2):
                    rows.append({"LGNUM":"PA2","LGTYP":"500","LGPLA":f"{prefix}{aisle:02d}{pos:02d}{level:02d}"})
    master=infer_spatial_master(rows)
    e_anchor={
        "anchor_id":"MODULE-PLACE::AM::E::A01",
        "physical_aisle_id":"PA::E::A01",
        "selectors":[
            {"zone_strategy":"BIN_PREFIX","zone":"E","aisle":1,"side":"LEFT","filter_side":True,"target_id":"MODULE:E:A01:LEFT"},
            {"zone_strategy":"BIN_PREFIX","zone":"E","aisle":1,"side":"RIGHT","filter_side":True,"target_id":"MODULE:E:A01:RIGHT"},
        ],
        "start":{"x":10,"y":10},"end":{"x":10,"y":100},"confirmed":True,
    }
    first=apply_layout_mapping(master,[e_anchor])
    assert first["summary"]["physical_aisles"] == 1
    e_count=sum(1 for x in first["locations"] if x["bin_name"].startswith("E01") and x["physical_geometry"]["x"] is not None)
    assert e_count == 8

    p_anchor={
        "anchor_id":"MODULE-PLACE::AM::P::A01",
        "physical_aisle_id":"PA::P::A01",
        "selectors":[
            {"zone_strategy":"BIN_PREFIX","zone":"P","aisle":1,"side":"LEFT","filter_side":True,"target_id":"MODULE:P:A01:LEFT"},
            {"zone_strategy":"BIN_PREFIX","zone":"P","aisle":1,"side":"RIGHT","filter_side":True,"target_id":"MODULE:P:A01:RIGHT"},
        ],
        "start":{"x":50,"y":10},"end":{"x":50,"y":100},"confirmed":True,
    }
    second=apply_layout_mapping(first,[p_anchor],merge_existing=True)
    assert second["summary"]["physical_aisles"] == 2
    assert {a["physical_aisle_id"] for a in second["layout_mapping"]["physical_aisles"]} == {"PA::E::A01","PA::P::A01"}
    assert {a["anchor_id"] for a in second["layout_mapping"]["anchors"]} == {"MODULE-PLACE::AM::E::A01","MODULE-PLACE::AM::P::A01"}
    assert second["layout_mapping"]["last_generation"]["anchors_processed"] == 1
    assert sum(1 for x in second["locations"] if x["bin_name"].startswith("E01") and x["physical_geometry"]["x"] is not None) == 8
    assert sum(1 for x in second["locations"] if x["bin_name"].startswith("P01") and x["physical_geometry"]["x"] is not None) == 8
