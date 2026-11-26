from pathlib import Path

from warehouse_des.spatial_master import apply_aisle_profile, get_aisle_profile
from warehouse_des.layout_mapping import build_aisle_modules


def _master():
    locs=[]
    for st, positions in (("500", (1,2)), ("520", (3,4))):
        for pos in positions:
            for lvl in (1,2):
                locs.append({
                    "warehouse_number":"PA2", "storage_type":st, "bin_name":f"E01{pos:02d}{lvl:02d}", "bin_prefix":"E", "zone_candidates":{"BIN_PREFIX":"E"},
                    "logical_structure":{"zone":"E","zone_strategy":"BIN_PREFIX","aisle":1,"bay":pos,"level":lvl,"side":"LEFT" if pos%2 else "RIGHT"}
                })
    return {"locations":locs}


def test_aisle_profile_is_not_keyed_by_storage_type():
    m=_master()
    sel={"zone_strategy":"BIN_PREFIX","zone":"E","aisle":1}
    m=apply_aisle_profile(m,sel,{"preset":"CUSTOM","bay_pitch_ft":5,"rack_depth_ft":4,"level_height_ft":6,"aisle_width_ft":14,"service_mode":"FORKLIFT"})
    p=get_aisle_profile(m,sel)
    assert p["bay_pitch_ft"] == 5
    modules=build_aisle_modules(m,{"zone_strategy":"BIN_PREFIX","zone":"E"})["modules"]
    a1=next(x for x in modules if x["primary_wms_aisle"]==1)
    assert a1["dimensions_ft"]["length"] == 20
    assert a1["dimensions_ft"]["rack_depth"] == 4
    assert {x["storage_type"] for x in a1["storage_type_composition"]} == {"500","520"}
    assert "storage_profiles_by_type" not in a1


def test_spatial_ui_has_no_storage_type_profile_selector():
    html=Path("studio/static/spatial_master.html").read_text()
    assert "Storage type to profile" not in html
    assert "Save Profile for Selected Storage Type" not in html
    assert "Aisle / Rack Physical Profile" in html
    assert "Storage Type is WMS metadata on bins only" in html
