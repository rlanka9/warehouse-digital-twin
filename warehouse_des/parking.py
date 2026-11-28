"""Compile authored parking against the existing executable travel network."""

from collections import Counter, defaultdict
from math import atan2, cos, degrees, hypot, isfinite, radians, sin

from warehouse_des.physical.occupancy import compile_profiles


def _number(value):
    try:
        result = float(value)
        return result if isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _numbers(row, *keys):
    return tuple(_number(row.get(key)) for key in keys)


def _modes(row):
    return {str(mode).lower() for mode in (row.get("resource_types") or [])}


def _coordinates(node):
    return (_number(node.get("x_ft", node.get("x"))), _number(node.get("y_ft", node.get("y"))))


def _overlap(a, b):
    def shape(values):
        x, y, length, width, angle, clearance = values
        angle = radians(angle)
        return (x, y), ((cos(angle), sin(angle)), (-sin(angle), cos(angle))), (
            length / 2 + clearance, width / 2 + clearance)

    center_a, axes_a, sizes_a = shape(a)
    center_b, axes_b, sizes_b = shape(b)
    delta = tuple(b - a for a, b in zip(center_a, center_b))

    def dot(u, v):
        return u[0] * v[0] + u[1] * v[1]

    return all(abs(dot(delta, axis)) + 1e-7 <
               sum(abs(dot(axis, local)) * size for local, size in zip(axes_a, sizes_a)) +
               sum(abs(dot(axis, local)) * size for local, size in zip(axes_b, sizes_b))
               for axis in (*axes_a, *axes_b))


def parking_shapes_overlap(a, b):
    radii = sum(hypot(shape[2]/2+shape[5], shape[3]/2+shape[5]) for shape in (a, b))
    return hypot(a[0]-b[0], a[1]-b[1]) <= radii and _overlap(a, b)


def _obstacles(layout):
    scale = _number((layout.get("canvas") or {}).get("feet_per_px")) or 1
    obstacles = []
    for item in [*(layout.get("racks") or []), *(layout.get("walls") or [])]:
        ox, oy, w, h = _numbers(item, "x", "y", "w", "h")
        if None not in (ox, oy, w, h) and w > 0 and h > 0 and item.get("enabled") is not False:
            obstacles.append(((ox+w/2)*scale, (oy+h/2)*scale, w*scale, h*scale, 0, 0))
    for wall in layout.get("walls") or []:
        if wall.get("enabled") is False or not wall.get("a") or not wall.get("b"):
            continue
        (ax, ay), (bx, by) = (tuple(map(_number, wall[key][:2])) for key in ("a", "b"))
        if None not in (ax, ay, bx, by):
            obstacles.append(((ax+bx)*scale/2, (ay+by)*scale/2, hypot(bx-ax, by-ay)*scale,
                              _number(wall.get("width_ft")) or .25, degrees(atan2(by-ay, bx-ax)), 0))
    return obstacles


def _parking_zone_bays(zone, report, nodes, edges, access_by_mode, profiles, assigned, obstacles, occupied):
    access = zone["access"]
    errors = report.setdefault("connection_errors", [])
    px, py = _numbers(access, "x_ft", "y_ft")
    path_id = access.get("path_id")
    modes = sorted(_modes(zone))
    path_edges = [edge for edge in edges if edge.get("path_id") == path_id] if path_id else []
    candidates = {node for edge in path_edges for node in (edge.get("from"), edge.get("to"))}
    if not candidates or None in (px, py):
        errors.append("Reconnect the zone to a travel path on the layout.")
        return []
    eligible = set.intersection(*(access_by_mode[mode] for mode in modes))
    nearby = []
    for nid in candidates & eligible:
        nx, ny = _coordinates(nodes[nid])
        if None not in (nx, ny):
            distance = hypot(px-nx, py-ny)
            if distance <= 5:
                nearby.append((distance, nid))
    nearby.sort()
    if not nearby:
        errors.append("This entrance cannot reach the main travel network and return. Check where its access path joins the main path.")
        return []
    if len(nearby) > 1 and nearby[1][0]-nearby[0][0] <= .05:
        errors.append("More than one travel node matches this entrance. Select a distinct junction.")
        return []
    _, hub = nearby[0]
    jx, jy = _coordinates(nodes[hub])
    report["access_node_id"] = hub
    report["access_point"] = {"x_ft": jx, "y_ft": jy}
    if nodes[hub].get("type") == "rack_access" or any(
            (e.get("control_group") or e.get("physical_aisle_id")) and hub in (e.get("from"), e.get("to"))
            for e in edges):
        errors.append("Connect the entrance outside the controlled picking aisle.")
        return []

    zx, zy, zw, zh = _numbers(zone, "x_ft", "y_ft", "width_ft", "height_ft")
    clearance = .5
    selected_profiles = [profiles.get(assigned.get(m, m)) or {} for m in modes]
    reach = max((max(p.get(field) or 0 for field in ("loaded_front_ft", "loaded_rear_ft",
                                                    "front_overhang_ft", "rear_overhang_ft"))
                 for p in selected_profiles), default=0)
    length = max(8, 2*(reach+clearance))
    width = max(4, 2*clearance+max((p.get("loaded_width_ft") or p.get("width_ft") or 0
                                    for p in selected_profiles), default=0))
    shortest = length/2 + reach + clearance
    farthest = 15 - 1e-6
    if shortest > farthest or hypot(max(zx-jx, jx-zx-zw, 0), max(zy-jy, jy-zy-zh, 0)) > farthest:
        errors.append("The entrance is too far for a straight bay connection. Connect a forklift path closer to the zone.")
        return []

    spans = {}
    for edge in edges:
        pair = (edge.get("from"), edge.get("to"))
        if any(n not in nodes for n in pair) or pair[::-1] in spans:
            continue
        (ax, ay), (bx, by) = (_coordinates(nodes[n]) for n in pair)
        if None in (ax, ay, bx, by):
            continue
        span = hypot(bx-ax, by-ay)
        if span > .01 and hypot((ax+bx)/2-jx, (ay+by)/2-jy) <= 24+span/2:
            spans[pair] = ((ax+bx)/2, (ay+by)/2, span, 0, degrees(atan2(by-ay, bx-ax)), 0)

    target_angle = degrees(atan2(zy+zh/2-jy, zx+zw/2-jx))
    viable = []
    blocked = False
    for angle in range(0, 360, 5):
        c, s = cos(radians(angle)), sin(radians(angle))
        dx = abs(c)*(length/2+clearance) + abs(s)*(width/2+clearance)
        dy = abs(s)*(length/2+clearance) + abs(c)*(width/2+clearance)
        # Test the longest, midpoint and shortest usable approach lengths.
        for radius in dict.fromkeys((farthest, (farthest+shortest)/2, shortest)):
            x, y = jx+radius*c, jy+radius*s
            if x-dx < zx or x+dx > zx+zw or y-dy < zy or y+dy > zy+zh:
                continue
            bay = (x, y, length, width, angle, clearance)
            approach = ((x+jx)/2, (y+jy)/2, radius, width, angle, clearance)
            if (any(parking_shapes_overlap(bay, shape) or parking_shapes_overlap(approach, shape)
                    for shape in obstacles) or any(parking_shapes_overlap(bay, shape) or
                    (hub not in ends and parking_shapes_overlap(approach, shape)) for ends, shape in spans.items())):
                blocked = True
                continue
            viable.append((bay, approach))

    def can_add(bay, approach, others):
        return not any(parking_shapes_overlap(bay, old_bay) or parking_shapes_overlap(approach, old_bay)
                       or (old_access is not None and (parking_shapes_overlap(bay, old_access)
                           or (old_hub != hub and parking_shapes_overlap(approach, old_access))))
                       for old_bay, old_access, old_hub in others)

    # Evaluate sweeps from both ends and from the center of the usable fan.
    def offset(pair):
        return (pair[0][4]-target_angle+180) % 360-180

    best = []
    for key in (offset, lambda pair: -offset(pair), lambda pair: abs(offset(pair))):
        placed = []
        for bay, approach in sorted(viable, key=key):
            if can_add(bay, approach, (*occupied, *placed)):
                placed.append((bay, approach, hub))
        if len(placed) > len(best):
            best = placed
    if not best:
        errors.append("The entrance or bay area crosses a rack, wall, or travel path."
                      if blocked else "No compatible bays fit inside the zone from this entrance.")
    occupied.extend(best)
    generated = []
    for index, (bay, _, _) in enumerate(sorted(best, key=lambda item: offset(item[:2])), 1):
        x, y, length, width, angle, clearance = bay
        generated.append({"id": f"{zone['id']}::auto-{angle:03d}", "zone_id": zone["id"],
                          "name": f"{zone.get('name') or 'Parking zone'} / {index}", "generated": True,
                          "type": "parking_position", "resource_types": modes, "x_ft": x, "y_ft": y,
                          "length_ft": length, "width_ft": width, "orientation_deg": angle,
                          "clearance_ft": clearance, "access": {"node_id": hub}})
    return generated


def _network_access(nodes, edges, mode):
    """Return nodes with round-trip access to the principal modal network."""
    aliases = {"picker": {"picker", "walk", "cart"}}.get(mode, {mode})
    forward, backward = defaultdict(set), defaultdict(set)
    for edge in edges:
        a, b = edge.get("from"), edge.get("to")
        if a == b or a not in nodes or b not in nodes:
            continue
        if not aliases.intersection(str(m).lower() for m in edge.get("modes") or ["walk"]):
            continue
        forward[a].add(b)
        backward[b].add(a)

    visited, order = set(), []
    for node in forward.keys() | backward.keys():
        if node in visited:
            continue
        visited.add(node)
        stack = [(node, iter(forward.get(node, ())))]
        while stack:
            current, neighbors = stack[-1]
            neighbor = next(neighbors, None)
            if neighbor is None:
                order.append(current)
                stack.pop()
            elif neighbor not in visited:
                visited.add(neighbor)
                stack.append((neighbor, iter(forward.get(neighbor, ()))))

    visited.clear()
    best, best_rank = set(), (0, 1, "")
    for node in reversed(order):
        if node in visited:
            continue
        component, stack = {node}, [node]
        visited.add(node)
        while stack:
            for neighbor in backward.get(stack.pop(), ()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    component.add(neighbor)
                    stack.append(neighbor)
        rank = (sum((nodes[n].get("kind") or nodes[n].get("type")) == "rack_access" for n in component),
                len(component), min(component))
        if len(component) > 1 and rank > best_rank:
            best, best_rank = component, rank
    return best


def compile_parking(layout, graph, supply=None):
    """Return diagnostics and compiled bays. Travel nodes and edges are unchanged."""
    bays = list(layout.get("parking_positions") or [])
    authored_positions = len(bays)
    zones = layout.get("parking_zones") or []
    supply = supply or {}
    strategy = supply.get("parking_idle_strategy") or "STAY_AT_LAST_ELIGIBLE_LOCATION"
    if strategy not in {"STAY_AT_LAST_ELIGIBLE_LOCATION", "RETURN_TO_HOME"}:
        raise ValueError(f"Unknown parking idle strategy: {strategy}")
    fleet = {mode: max(0, int(_number(supply.get(key)) or 0)) for mode, key in
             (("forklift", "forklifts"), ("picker", "pickers"), ("amr", "amrs"), ("agv", "agvs"))}
    ids = Counter(row.get("id") for row in (*bays, *zones))
    zone_reports, zone_by_id = [], {}
    for zone in zones:
        zone_id = zone.get("id")
        x, y, width, height = _numbers(zone, "x_ft", "y_ft", "width_ft", "height_ft")
        errors = []
        if not zone_id or ids[zone_id] != 1:
            errors.append("Missing or duplicate parking ID")
        if None in (x, y, width, height) or min(width, height) <= 0:
            errors.append("Invalid zone boundary")
        if not _modes(zone):
            errors.append("Choose eligible resource types")
        report = {"id": zone_id, "errors": errors, "enabled": zone.get("enabled", True),
                  "position_ids": [], "capacity": 0}
        zone_reports.append(report)
        zone_by_id[zone_id] = (zone, report)

    automatic = [(zone, report) for zone, report in zip(zones, zone_reports)
                 if zone.get("access") and report["enabled"] and not report["errors"]]
    nodes = {row["id"]: row for row in graph.get("nodes", []) if row.get("id")} if bays or automatic else {}
    edges = graph.get("edges", [])
    edge_ids = {edge.get("id") for edge in edges} if nodes else set()
    access_by_mode = {}
    obstacles = _obstacles(layout) if nodes else []
    if automatic:
        profiles = compile_profiles(supply)
        occupied = []
        for bay in bays:
            shape = _numbers(bay, "x_ft", "y_ft", "length_ft", "width_ft", "orientation_deg", "clearance_ft")
            if bay.get("enabled", True) and None not in shape and min(shape[2:4]) > 0 and shape[5] >= 0:
                occupied.append((shape, None, None))
        for zone, report in sorted(automatic, key=lambda item: item[0]["id"]):
            for mode in _modes(zone):
                if mode not in access_by_mode:
                    access_by_mode[mode] = _network_access(nodes, edges, mode)
            generated = _parking_zone_bays(zone, report, nodes, edges, access_by_mode, profiles,
                                           supply.get("profile_by_mode") or {}, obstacles, occupied)
            report["generated_positions"] = len(generated)
            bays.extend(generated)
            ids.update(bay["id"] for bay in generated)
    positions, geometry = [], []
    for bay in bays:
        bay_id, zone_id = bay.get("id"), bay.get("zone_id")
        errors = []
        modes = _modes(bay)
        values = _numbers(bay, "x_ft", "y_ft", "length_ft", "width_ft", "orientation_deg", "clearance_ft")
        x, y, length, width, angle, clearance = values
        enabled = bool(bay.get("enabled", True))
        dimensions_valid = None not in values and min(length, width) > 0 and clearance >= 0
        if not isinstance(bay_id, str) or not bay_id.strip() or ids[bay_id] != 1:
            errors.append("Missing or duplicate parking ID")
        if not dimensions_valid:
            errors.append("Invalid position, dimensions, orientation or clearance")
        if not modes:
            errors.append("Choose eligible resource types")
        if zone_id:
            zone, zone_report = zone_by_id.get(zone_id, (None, None))
            if zone is None:
                errors.append("Unknown parking zone")
            else:
                zone_report["position_ids"].append(bay_id)
                enabled = enabled and bool(zone_report["enabled"])
                if zone_report["errors"]:
                    errors.append("Invalid parking zone")
                elif dimensions_valid:
                    zx, zy, zw, zh = _numbers(zone, "x_ft", "y_ft", "width_ft", "height_ft")
                    a = radians(angle)
                    dx = abs(cos(a)) * length / 2 + abs(sin(a)) * width / 2
                    dy = abs(sin(a)) * length / 2 + abs(cos(a)) * width / 2
                    if x - dx < zx or y - dy < zy or x + dx > zx + zw or y + dy > zy + zh:
                        errors.append("Parking bay is outside its zone")
                if not modes <= _modes(zone):
                    errors.append("Resource types are incompatible with the parking zone")

        access = bay.get("access") or {}
        access_x, access_y = _numbers(access, "x_ft", "y_ft")
        node_id = access.get("node_id")
        if node_id and node_id in nodes and access_x is None and access_y is None:
            access_x, access_y = _coordinates(nodes[node_id])
        connected, distance = False, None
        if node_id and node_id not in nodes:
            errors.append(f"Access node {node_id} does not exist in the executable travel network")
        elif not dimensions_valid or None in (access_x, access_y):
            errors.append("Author a travel-network access point or select a travel node")
        elif hypot(access_x - x, access_y - y) > max(15, length / 2 + clearance):
            errors.append("Access connection is too far from the bay")
        else:
            for mode in modes:
                if mode not in access_by_mode:
                    access_by_mode[mode] = _network_access(nodes, graph.get("edges", []), mode)
            eligible = set.intersection(*(access_by_mode[mode] for mode in modes)) if modes else set()
            candidates = []
            for candidate in ([node_id] if node_id else eligible):
                if candidate not in eligible:
                    continue
                nx, ny = _coordinates(nodes[candidate])
                if None not in (nx, ny):
                    candidates.append((hypot(nx - access_x, ny - access_y), candidate))
            candidates.sort()
            if not candidates:
                errors.append("Access does not connect to an executable route for all eligible resource types")
            else:
                distance, mapped = candidates[0]
                nx, ny = _coordinates(nodes[mapped])
                if distance > 5 or hypot(nx - x, ny - y) > max(15, length / 2 + clearance):
                    errors.append("Travel node is too far from the access or bay")
                elif not node_id and len(candidates) > 1 and candidates[1][0] - distance <= .05:
                    errors.append("Ambiguous travel node mapping. Select a node explicitly")
                else:
                    node_id, connected = mapped, True
        parking_node = f"PARKING::{bay_id}"
        if parking_node in nodes or parking_node in edge_ids:
            errors.append("Parking node or connection ID conflicts with the travel network")
        if connected and hypot(nx - x, ny - y) < 1e-6:
            errors.append("Bay center coincides with its access junction")
        positions.append({"id": bay_id, "zone_id": zone_id, "enabled": enabled, "errors": errors,
                          "generated": bay.get("generated", False),
                          **{key: bay.get(key) for key in ("name", "x_ft", "y_ft", "length_ft", "width_ft",
                                                           "orientation_deg", "clearance_ft", "dedicated_resource_id")},
                          "connected": connected, "access_node_id": node_id if connected else None, "node_id": None,
                          "mapping_distance_ft": round(distance, 3) if distance is not None else None,
                          "resource_types": sorted(modes)})
        geometry.append(values if dimensions_valid and enabled else None)

    overlapping = set()
    for i, a in enumerate(geometry):
        if a is None:
            continue
        for j in range(i + 1, len(geometry)):
            if geometry[j] is not None and _overlap(a, geometry[j]):
                positions[i]["errors"].append(f"Overlaps position {positions[j]['id']}")
                positions[j]["errors"].append(f"Overlaps position {positions[i]['id']}")
                overlapping.update((i, j))
    capacity, compiled = Counter(), []
    for bay, report in zip(bays, positions):
        report["valid"] = not report["errors"]
        if report["enabled"] and report["valid"] and report["connected"]:
            capacity.update(report["resource_types"])
            report["node_id"] = f"PARKING::{bay['id']}"
            junction = report["access_node_id"]
            nx, ny = _coordinates(nodes[junction])
            connection = {"id": report["node_id"], "a": report["node_id"], "b": junction,
                          "distance_ft": hypot(float(bay["x_ft"]) - nx, float(bay["y_ft"]) - ny),
                          "bidirectional": True, "allowed_modes": report["resource_types"], "capacity": 1}
            compiled.append({**bay, "resource_types": report["resource_types"], "access_node_id": junction,
                             "connection": connection, "node_id": report["node_id"],
                             "mapping_distance_ft": report["mapping_distance_ft"]})
            if report["zone_id"]:
                zone_by_id[report["zone_id"]][1]["capacity"] += 1
    return {"zones": zone_reports, "positions": positions, "compiled": compiled, "idle_strategy": strategy,
            "obstacles": obstacles,
            "summary": {"authored_zones": len(zones), "authored_positions": authored_positions,
                        "generated_positions": len(bays)-authored_positions,
                        "enabled_positions": sum(p["enabled"] for p in positions),
                        "valid_positions": sum(p["valid"] for p in positions),
                        "connected_positions": sum(p["connected"] for p in positions),
                        "compiled_positions": len(compiled),
                        "invalid_positions": sum(not p["valid"] for p in positions),
                        "disconnected_positions": sum(not p["connected"] for p in positions),
                        "overlapping_positions": len(overlapping), "fleet": fleet,
                        "capacity": {mode: capacity[mode] for mode in sorted(set(fleet) | capacity.keys())},
                        "shortage": {mode: max(0, count - capacity[mode]) for mode, count in fleet.items()}}}
