import pytest

from warehouse_des.physical.occupancy import (
    EXCLUSIVE, FOLLOWING, FT_PER_M, FT_S_PER_MPH, LANES, compile_occupancy, following_configuration_id,
    compile_profiles, required_clearance_ft,
)


def test_following_calculation_and_legacy_profiles():
    assert FT_PER_M * .3048 == pytest.approx(1)
    assert FT_S_PER_MPH * 3600 == pytest.approx(5280)
    assert required_clearance_ft(2, 4, 1, 2) == 10
    assert required_clearance_ft(2, 0, 0, 2) == 2
    assert required_clearance_ft(2, 4, 1, 0) is None
    assert required_clearance_ft(2, 4, None, 2) is None
    legacy = compile_profiles({"forklift_speed_ft_s": 6})["forklift"]
    assert legacy["max_speed_ft_s"] == 6
    assert legacy["width_ft"] is None and "width_ft" in legacy["missing"]
    assert "max_speed_ft_s" not in legacy["missing"]


def test_following_identity_excludes_session_overrides_and_derived_parking():
    layout = {"paths": [{"id": "main", "occupancy": {"mode": FOLLOWING}}],
              "travel_graph": {"edges": [{"id": "E", "from": "A", "to": "B"}]}}
    supply = {"profile_by_mode": {"forklift": "lift"}, "physical_profiles": {"lift": {"width_ft": 5}}}
    identity = following_configuration_id(layout, supply)
    assert following_configuration_id(layout, {**supply, "forklifts": 4, "forklift_speed_ft_s": 6}) == identity
    layout["travel_graph"]["parking"] = {"summary": {}}
    assert following_configuration_id(layout, supply) == identity
    supply["physical_profiles"]["lift"]["width_ft"] = 6
    assert following_configuration_id(layout, supply) != identity


def test_profile_issues_link_conflicting_values_to_corresponding_inputs():
    profile = compile_profiles({"physical_profiles": {"forklift": {
        "length_ft": 4, "front_overhang_ft": 1, "rear_overhang_ft": 6,
        "width_ft": 4, "loaded_rear_ft": 2, "loaded_width_ft": 3,
    }}})["forklift"]
    assert profile["issues"][0]["fields"] == ["length_ft", "front_overhang_ft", "rear_overhang_ft"]
    assert "Front 1 ft + rear 6 ft = 7 ft" in profile["issues"][0]["message"]
    assert {tuple(issue["fields"]) for issue in profile["issues"][1:]} == {
        ("loaded_rear_ft", "rear_overhang_ft"), ("loaded_width_ft", "width_ft")
    }
    assert "response_delay_s" in profile["missing"]


def test_centered_maximum_envelope_uses_only_the_two_authored_dimensions():
    profile = compile_profiles({"physical_profiles": {"forklift": {
        "envelope_model": "centered_maximum", "length_ft": 6, "width_ft": 3,
    }}})["forklift"]
    assert profile["front_overhang_ft"] == profile["rear_overhang_ft"] == 3
    assert profile["loaded_front_ft"] == profile["loaded_rear_ft"] == profile["loaded_width_ft"] == 3
    assert profile["issues"] == []
    assert "response_delay_s" in profile["missing"]
    assert "loaded_front_ft" not in profile["missing"]


def test_segment_override_inherits_the_rest_of_its_path_policy():
    members = [{"id":"AB", "a":"A", "b":"B", "allowed_modes":["forklift"]},
               {"id":"BA", "a":"B", "b":"A", "allowed_modes":["forklift"]}]
    layout = {"paths": [{"id":"main", "occupancy":{"mode":EXCLUSIVE, "max_speed_ft_s":5},
                        "occupancy_overrides":{"SEG::A::B":{"max_speed_ft_s":3}}}]}
    graph = {"edges":[{"id":edge["id"], "path_id":"main"} for edge in members]}
    compile_occupancy(layout, graph, members, {})
    assert [edge["occupancy"]["policy"] for edge in members] == [
        {"mode":EXCLUSIVE, "max_speed_ft_s":3}, {"mode":EXCLUSIVE, "max_speed_ft_s":3}]


@pytest.mark.parametrize("case, error", [
    ("valid", ""), ("narrow", "too narrow"), ("controlled", "require exclusive"),
    ("conflict", "Conflicting"), ("bad_vehicle", "Incomplete"),
    ("unknown", "Incompatible"), ("disabled", ""), ("lanes", ""), ("legacy", ""),
])
def test_opposite_edges_share_compilation_and_exclusive_enforcement(case, error):
    config = {"length_ft": 8, "width_ft": 3, "front_overhang_ft": 5, "rear_overhang_ft": 3,
              "loaded_front_ft": 6, "loaded_rear_ft": 3, "loaded_width_ft": 3,
              "max_speed_ft_s": 4, "accel_ft_s2": 2, "service_decel_ft_s2": 2,
              "turn_speed_ft_s": 2, "response_delay_s": 1, "minimum_clearance_ft": 2}
    policy = {"mode": FOLLOWING, "directions": "both", "resource_types": ["forklift"],
              "corridor_width_ft": 4, "max_speed_ft_s": 4}
    edges = [{"id": "ab", "a": "A", "b": "B", "allowed_modes": ["forklift"]},
             {"id": "ba", "a": "B", "b": "A", "allowed_modes": ["forklift"]}]
    if case == "narrow":
        policy["corridor_width_ft"] = 2
    if case == "controlled":
        edges[0]["control_group"] = "aisle"
    if case == "bad_vehicle":
        config["front_overhang_ft"] = 2
    if case == "unknown":
        policy["resource_types"] = ["unknown"]
    if case == "disabled":
        policy["enabled"] = False
    if case == "lanes":
        policy["mode"] = LANES
    graph = {"edges": [{"id": "ab", "path_id": "primary"},
                       {"id": "ba", "path_id": "other" if case == "conflict" else "primary"}]}
    paths = [] if case == "legacy" else [{"id": "primary", "occupancy": policy}]
    compile_occupancy({"paths": paths}, graph, edges, compile_profiles({"physical_profiles": {"forklift": config}}))
    if case == "legacy":
        assert all("occupancy" not in e for e in edges)
        return
    for edge in edges:
        occupancy = edge["occupancy"]
        assert occupancy["enforced"] == EXCLUSIVE
        assert occupancy["compiled"] == {"valid": FOLLOWING, "lanes": LANES}.get(case, EXCLUSIVE)
        if error:
            assert any(error in message for message in occupancy["errors"])
        if case == "valid":
            assert occupancy["required_clearance_ft"] == {"forklift": 10}
