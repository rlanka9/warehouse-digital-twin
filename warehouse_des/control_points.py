"""Compile authored traffic controls against executable travel nodes."""
from collections import Counter
import hashlib
import json
import math


VEHICLE_MODES = {"forklift", "agv", "amr"}
CONTROL_TYPES = {"stop", "yield", "right_of_way"}
MAX_MAPPING_DISTANCE_FT = 5.0
AMBIGUITY_FT = 0.05


def control_configuration_id(layout):
    """Compare authored geometry and policies without relying on save timestamps."""
    keys = ("canvas", "paths", "connectors", "no_connect_crossings", "network_repair_bridges",
            "aisle_mouths", "stations", "transfers",
            "operational_zones", "traffic_controls", "traffic_policies", "traffic_policy_points")
    data = {key: layout.get(key) for key in keys}
    graph = layout.get("travel_graph") or {}
    for key in ("traffic_policies", "traffic_policy_points"):
        if key not in layout:
            data[key] = graph.get(key)
    data["rack_access"] = [
        (rack.get("id"), rack.get("access_points")) for rack in (layout.get("racks") or [])
    ]
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def control_points_for_layout(layout, compiled_points):
    """Use the authored layout when available, retaining support for graph-only packages."""
    authored = layout.get("traffic_policy_points")
    if not isinstance(authored, list):
        return compiled_points
    scale = (layout.get("canvas") or {}).get("feet_per_px", 1)

    def coordinate(value):
        try:
            converted = float(value) * float(scale)
            return converted if math.isfinite(converted) else None
        except (ValueError, TypeError):
            return None

    return [
        {**point, "authored_x":point.get("x"), "authored_y":point.get("y"),
         "x_ft":coordinate(point["x"]) if "x" in point else point.get("x_ft"),
         "y_ft":coordinate(point["y"]) if "y" in point else point.get("y_ft"),
         "stop_seconds_override":point.get("stop_seconds"), "approach_speed_mph_override":point.get("approach_speed_mph"),
         "right_of_way_override":point.get("right_of_way")}
        for point in authored
    ]


def map_control_points(points, nodes, edges, reachable, warehouse_id, policies):
    # Search travel intersections instead of coincident rack-access/transfer aliases.
    travel_nodes = {node["id"]: node for node in nodes if node["kind"] in {"intersection", "aisle_mouth"}}
    incoming = {}
    for edge in edges:
        modes = VEHICLE_MODES.intersection(edge["allowed_modes"])
        if modes and edge.get("distance_ft", 1)>0 and edge["a"] in reachable and edge["b"] in reachable:
            incoming.setdefault(edge["b"], set()).update(modes)

    diagnostics = []
    for authored in points:
        fields = ("id", "name", "authored_x", "authored_y", "x_ft", "y_ft", "enabled", "rule_type",
                  "node_id", "stop_seconds", "approach_speed_mph", "right_of_way",
                  "stop_seconds_override", "approach_speed_mph_override", "right_of_way_override")
        point = {field: authored[field] for field in fields if field in authored}
        point["warehouse_id"] = warehouse_id
        point["enabled"] = point.get("enabled") is not False
        point["rule_type"] = point.get("rule_type") or "stop"
        point["requested_node_id"] = point.pop("node_id", None)
        point.update(node_id=None, mapping_distance_ft=None, compiled_x_ft=None, compiled_y_ft=None,
                     mapping_error=None, mapped=False)
        diagnostics.append(point)
        try:
            x, y = float(point["x_ft"]), float(point["y_ft"])
            for field, default in (("stop_seconds", "junction_stop_seconds"),
                                   ("approach_speed_mph", "approach_speed_mph")):
                raw = point.get(field)
                value = float(policies.get(default, 0) if raw is None else raw)
                if not math.isfinite(value) or value < 0:
                    raise ValueError
                point[field] = value
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            point["mapping_error"] = "Invalid authored coordinates or numeric policy"
            continue
        point["right_of_way"] = point.get("right_of_way") or policies.get("right_of_way") or "FIFO"
        point["effective_stop_seconds"] = point["stop_seconds"] if point["rule_type"]=="stop" else 0
        if not point["enabled"]:
            continue
        if not point.get("id") or point["rule_type"] not in CONTROL_TYPES:
            point["mapping_error"] = "Missing stable ID or unsupported control point type"
            continue
        requested = point["requested_node_id"]
        if requested is not None and not isinstance(requested, str):
            point["mapping_error"] = "Assigned travel node ID is invalid"
            continue
        candidates = [travel_nodes[requested]] if requested in travel_nodes else [] if requested else travel_nodes.values()
        distances = sorted((math.hypot(node["x"]-x, node["y"]-y), node["id"]) for node in candidates)
        if not distances:
            point["mapping_error"] = "Assigned travel node is missing or ineligible" if requested else "No travel intersection"
            continue
        distance, node_id = distances[0]
        node = travel_nodes[node_id]
        point.update(node_id=node_id, mapping_distance_ft=round(distance, 3),
                     compiled_x_ft=node["x"], compiled_y_ft=node["y"])
        if distance > MAX_MAPPING_DISTANCE_FT:
            point["mapping_error"] = f"Travel node is more than {MAX_MAPPING_DISTANCE_FT:g} ft away"
        elif len(distances) > 1 and distances[1][0] - distance <= AMBIGUITY_FT:
            point["mapping_error"] = "Ambiguous travel nodes at nearly the same distance"
        elif node_id not in incoming:
            point["mapping_error"] = "Travel node has no reachable vehicle-compatible incoming edge"
        else:
            point["allowed_modes"] = sorted(incoming[node_id])
            point["mapped"] = True

    ids = Counter(point.get("id") for point in diagnostics if point["enabled"])
    nodes_claimed = Counter(point["node_id"] for point in diagnostics if point["mapped"])
    for point in diagnostics:
        if point["mapped"] and (ids[point["id"]] > 1 or nodes_claimed[point["node_id"]] > 1):
            point["mapped"] = False
            point["mapping_error"] = "Conflicting control points share an ID or travel node"
    return diagnostics
