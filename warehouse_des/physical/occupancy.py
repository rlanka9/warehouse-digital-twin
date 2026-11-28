"""Authoring and diagnostics for future distance-based following."""

from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite

EXCLUSIVE = "EXCLUSIVE_SINGLE_VEHICLE"
FOLLOWING = "SAME_DIRECTION_FOLLOWING"
LANES = "DIRECTIONAL_LANES"
FT_PER_M = 1 / 0.3048
FT_S_PER_MPH = 5280 / 3600

FIELDS = (
    "length_ft", "width_ft", "front_overhang_ft", "rear_overhang_ft",
    "loaded_front_ft", "loaded_rear_ft", "loaded_width_ft", "max_speed_ft_s",
    "accel_ft_s2", "service_decel_ft_s2", "turn_speed_ft_s",
    "response_delay_s", "minimum_clearance_ft",
)
ZERO_ALLOWED = {"front_overhang_ft", "rear_overhang_ft", "response_delay_s", "minimum_clearance_ft"}


def following_configuration_id(layout, supply):
    """Identity of the warehouse inputs used by following validation."""
    graph = layout.get("travel_graph") or {}
    inputs = {
        "paths": layout.get("paths") or [], "nodes": graph.get("nodes") or [],
        "edges": [{k: v for k, v in edge.items() if k != "occupancy"}
                  for edge in graph.get("edges") or []],
        "controls": graph.get("traffic_controls") or [],
        "policy": layout.get("traffic_policies", graph.get("traffic_policies")) or {},
        "points": layout.get("traffic_policy_points", graph.get("traffic_policy_points")) or [],
        "profiles": supply.get("physical_profiles") or {},
        "assignment": supply.get("profile_by_mode") or {},
    }
    serialized = json.dumps(inputs, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(serialized.encode()).hexdigest()


def number(value, *, zero=False):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if isfinite(value) and (value >= 0 if zero else value > 0) else None


def required_clearance_ft(minimum_ft, speed_ft_s, delay_s, deceleration_ft_s2):
    """Bumper clearance for a follower assuming the leader stops immediately."""
    minimum, speed, delay, deceleration = (
        number(minimum_ft, zero=True), number(speed_ft_s, zero=True),
        number(delay_s, zero=True), number(deceleration_ft_s2),
    )
    if None in (minimum, speed, delay, deceleration):
        return None
    return minimum + speed * delay + speed**2 / (2 * deceleration)


def compile_profiles(supply):
    authored = supply.get("physical_profiles") or {}
    profiles = {}
    for profile_id in dict.fromkeys(("forklift", *authored)):
        raw = authored.get(profile_id) or {}
        mode = raw.get("travel_mode", profile_id)
        values = dict(raw)
        centered = raw.get("envelope_model") == "centered_maximum"
        if centered:
            # The two measurements describe the largest operating envelope.
            length = number(values.get("length_ft"))
            half = length / 2 if length is not None else None
            values.update(front_overhang_ft=half, rear_overhang_ft=half,
                          loaded_front_ft=half, loaded_rear_ft=half,
                          loaded_width_ft=number(values.get("width_ft")))
        inherited = {"max_speed_ft_s": "forklift_speed_ft_s", "accel_ft_s2": "forklift_accel_ft_s2",
                     "service_decel_ft_s2": "forklift_decel_ft_s2", "turn_speed_ft_s": "forklift_turn_speed_ft_s"}
        if mode == "forklift":
            for field, source in inherited.items():
                if values.get(field) is None:
                    values[field] = supply.get(source)
        profile = {key: number(values.get(key), zero=key in ZERO_ALLOWED) for key in FIELDS}
        derived = {"front_overhang_ft", "rear_overhang_ft", "loaded_front_ft",
                   "loaded_rear_ft", "loaded_width_ft"} if centered else set()
        missing = [key for key in FIELDS if values.get(key) is None and key not in derived]
        errors = [f"Invalid {key}" for key in FIELDS if values.get(key) is not None and profile[key] is None]
        issues = [{"fields": [key], "code": "invalid_number",
                   "message": "Enter a finite number, zero or greater." if key in ZERO_ALLOWED
                   else "Enter a finite number greater than zero."}
                  for key in FIELDS if values.get(key) is not None and profile[key] is None]
        length, front, rear = (profile[k] for k in ("length_ft", "front_overhang_ft", "rear_overhang_ft"))
        if None not in (length, front, rear) and abs(front + rear - length) > .01:
            errors.append("Front and rear overhang must add up to vehicle length")
            issues.append({"fields": ["length_ft", "front_overhang_ft", "rear_overhang_ft"],
                           "code": "length_mismatch",
                           "message": f"Front {front:g} ft + rear {rear:g} ft = {front + rear:g} ft. "
                                      f"This must equal the unloaded length of {length:g} ft. Verify all three measurements."})
        for loaded, unloaded in (("loaded_front_ft", "front_overhang_ft"), ("loaded_rear_ft", "rear_overhang_ft"),
                                 ("loaded_width_ft", "width_ft")):
            if None not in (profile[loaded], profile[unloaded]) and profile[loaded] < profile[unloaded]:
                errors.append(f"{loaded} must cover the unloaded vehicle")
                labels = {"loaded_front_ft": "front reach", "loaded_rear_ft": "rear reach", "loaded_width_ft": "width"}
                label = labels[loaded]
                issues.append({"fields": [loaded, unloaded], "code": "loaded_envelope",
                               "message": f"Loaded {label} ({profile[loaded]:g} ft) must cover the unloaded "
                                          f"{label} ({profile[unloaded]:g} ft)."})
        profiles[profile_id] = {**profile, "id": profile_id, "name": raw.get("name") or profile_id,
                                "authored": profile_id in authored,
                                "envelope_model": "centered_maximum" if centered else "custom",
                                "travel_mode": mode, "reference_point": "travel pose on path centerline",
                                "missing": missing, "errors": errors, "issues": issues}
    return profiles


def compile_occupancy(layout, graph, physical_edges, profiles):
    paths = {p["id"]: p for p in layout.get("paths", []) if "id" in p}
    raw_edges = {e["id"]: e for e in graph["edges"] if "id" in e}
    groups = defaultdict(list)
    for edge in physical_edges:
        groups[tuple(sorted((edge["a"], edge["b"])))].append(edge)
    for endpoints, members in groups.items():
        configured = []
        permitted_directions = set()
        segment_id = "SEG::" + "::".join(endpoints)
        for edge in members:
            raw_edge = raw_edges.get(edge["id"], {})
            path = paths.get(raw_edge.get("path_id"), {})
            policy = path.get("occupancy", raw_edge.get("occupancy")) or {}
            override = (path.get("occupancy_overrides") or {}).get(segment_id)
            if override:
                policy = {**policy, **override}
            configured.append(policy)
            permitted_directions.add(path.get("direction", raw_edge.get("direction", "both")))
        if not any(configured):
            continue
        policy = configured[0]
        mode = policy.get("mode", EXCLUSIVE)
        errors = []
        if any(item != policy for item in configured[1:]):
            errors.append("Conflicting occupancy policies for the same physical segment")
        if mode not in (EXCLUSIVE, FOLLOWING, LANES):
            errors.append("Unknown occupancy mode")
        if mode != EXCLUSIVE and any(e.get("control_group") or e.get("physical_aisle_id") for e in members):
            errors.append("Controlled or physical picking aisles require exclusive occupancy")
        required = {}
        if mode == FOLLOWING and policy.get("enabled", True):
            width = number(policy.get("corridor_width_ft"))
            speed = number(policy.get("max_speed_ft_s"))
            clearance = number(policy.get("clearance_ft"), zero=True)
            if width is None:
                errors.append("Set a positive known corridor width in path occupancy")
            if speed is None:
                errors.append("Set a positive maximum speed in path occupancy")
            if policy.get("clearance_ft") is not None and clearance is None:
                errors.append("Invalid following clearance override")
            if policy.get("directions") not in ("forward", "reverse", "both"):
                errors.append("Choose permitted travel directions")
            elif permitted_directions - {"both", policy["directions"]}:
                errors.append("Occupancy direction conflicts with authored travel direction")
            ids = policy.get("resource_types") or []
            if not ids:
                errors.append("Choose permitted resource profiles")
            for profile_id in ids:
                profile = profiles.get(profile_id)
                if not profile or any(profile["travel_mode"] not in edge["allowed_modes"] for edge in members):
                    errors.append(f"Incompatible resource profile {profile_id}")
                    continue
                if profile["missing"] or profile["errors"]:
                    errors.append(f"Incomplete or invalid resource profile {profile_id}")
                    continue
                if width is not None and width < profile["loaded_width_ft"]:
                    errors.append(f"Corridor too narrow for loaded resource {profile_id}")
                if speed is not None:
                    required[profile_id] = required_clearance_ft(
                        clearance if clearance is not None else profile["minimum_clearance_ft"],
                        min(speed, profile["max_speed_ft_s"]), profile["response_delay_s"], profile["service_decel_ft_s2"])
        compiled = mode if not errors and policy.get("enabled", True) else EXCLUSIVE
        for edge, authored in zip(members, configured):
            raw_edge = raw_edges.get(edge["id"], {})
            first = members[0]
            direction = "forward" if edge["a"] == first["a"] else "reverse"
            if raw_edge.get("direction") == "reverse":
                direction = "reverse"
            edge["occupancy"] = {"authored": authored.get("mode", EXCLUSIVE), "compiled": compiled,
                                 "enforced": EXCLUSIVE, "policy": authored, "errors": errors,
                                 "path_id": raw_edge.get("path_id"), "path_direction": direction,
                                 "graph_width_ft": raw_edge.get("width_ft"),
                                 "required_clearance_ft": required}
