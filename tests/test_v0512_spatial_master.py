from warehouse_des.spatial_master import infer_spatial_master, designer_mapping_rows


def sample_rows():
    rows=[]
    for aisle in (1,2):
        for pos in (8,10,12,14,16):
            for level in (1,2,3):
                rows.append({"LGNUM":"PA2","LGTYP":"400","LGPLA":f"W{aisle:02d}{pos:02d}{level:02d}"})
    return rows


def test_infers_structure_without_xy():
    m=infer_spatial_master(sample_rows())
    assert m["summary"]["locations"] == 30
    assert m["summary"]["with_wms_xy"] == 0
    assert m["summary"]["candidate_structures"] == 2
    first=m["locations"][0]
    assert first["logical_structure"]["aisle"] == 1
    assert first["logical_structure"]["bay"] == 8
    assert first["logical_structure"]["level"] == 1
    assert first["physical_geometry"]["x"] is None
    assert first["mapping"]["status"] == "STRUCTURE_INFERRED"


def test_designer_mapping_uses_stable_wms_identity():
    m=infer_spatial_master(sample_rows())
    rows=designer_mapping_rows(m)
    assert len(rows)==30
    assert rows[0]["rack"]=="W-A01-RIGHT"
    assert rows[0]["bin_name"]=="W010801"
    assert rows[0]["warehouse"]=="PA2"


def test_anomaly_is_reviewed_not_fabricated():
    rows=sample_rows()+[{"LGNUM":"PA2","LGTYP":"400","LGPLA":"SPECIAL-BIN"}]
    m=infer_spatial_master(rows)
    bad=next(x for x in m["locations"] if x["bin_name"]=="SPECIAL-BIN")
    assert bad["mapping"]["status"]=="UNMAPPED"
    assert bad["logical_structure"]["aisle"] is None
    assert m["summary"]["anomalies"] >= 1


def test_all_zero_sap_coordinates_are_treated_as_unmaintained():
    rows=sample_rows()
    for r in rows:
        r.update({"X Coordinate":"0","Y Coordinate":"0","Z Coordinate":"0"})
    m=infer_spatial_master(rows)
    assert m["summary"]["with_wms_xy"] == 0
    assert m["summary"]["zero_xy_treated_as_missing"] is True
    assert m["locations"][0]["physical_geometry"]["x"] is None
    assert m["locations"][0]["mapping"]["status"] == "STRUCTURE_INFERRED"


def test_zone_is_optional_and_bin_prefix_can_drive_hierarchy():
    from warehouse_des.spatial_master import build_layout_hierarchy
    rows=sample_rows()+[{**r,"LGPLA":"E"+r["LGPLA"][1:]} for r in sample_rows()]
    m=infer_spatial_master(rows)
    assert m["zone_inference"]["recommended_strategy"] == "BIN_PREFIX"
    h=build_layout_hierarchy(m,"BIN_PREFIX")
    assert h["zone_enabled"] is True
    assert h["summary"]["zones"] == 2
    assert {z["label"] for z in h["zones"]} == {"W","E"}
    assert h["summary"]["aisle_groups"] == 4
    no_zone=build_layout_hierarchy(m,"NONE")
    assert no_zone["zone_enabled"] is False
    assert no_zone["summary"]["zones"] == 0
    assert no_zone["summary"]["aisle_groups"] == 2


def test_storage_section_can_be_selected_as_zone_dimension():
    from warehouse_des.spatial_master import build_layout_hierarchy
    rows=sample_rows()
    for i,r in enumerate(rows):
        r["LGBER"]="FAST" if i < 15 else "SLOW"
    m=infer_spatial_master(rows)
    h=build_layout_hierarchy(m,"STORAGE_SECTION")
    assert h["zone_enabled"] is True
    assert {z["label"] for z in h["zones"]} == {"FAST","SLOW"}


def test_storage_profile_is_persistent_and_independent_of_xy():
    from warehouse_des.spatial_master import infer_spatial_master, apply_storage_profile, get_storage_profile
    m=infer_spatial_master(sample_rows())
    sel={"zone_strategy":"BIN_PREFIX","zone":"W","storage_type":"400"}
    m2=apply_storage_profile(m,sel,{"preset":"PALLET_RACK","bay_pitch_ft":4.5,"rack_depth_ft":3.75,"level_height_ft":5,"aisle_width_ft":13,"access_sides":"BOTH","service_mode":"FORKLIFT"})
    p=get_storage_profile(m2,sel)
    assert p["preset"] == "PALLET_RACK"
    assert p["bay_pitch_ft"] == 4.5
    assert all(x["physical_geometry"]["x"] is None for x in m2["locations"])
