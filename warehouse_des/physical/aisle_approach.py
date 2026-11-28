"""Validate dedicated, one-way waiting approaches to controlled picking aisles."""

from collections import defaultdict
from math import hypot

from warehouse_des.control_points import VEHICLE_MODES
from warehouse_des.physical.occupancy import number


def compile_aisle_approaches(traffic):
    inbound, outbound = defaultdict(list), defaultdict(list)
    for edge in traffic.net.edges.values():
        if not VEHICLE_MODES.intersection(edge.allowed_modes):
            continue
        inbound[edge.b].append(edge)
        outbound[edge.a].append(edge)
        if edge.bidirectional:
            inbound[edge.a].append(edge)
            outbound[edge.b].append(edge)
    profile = traffic.following.profile("forklift")
    approaches, refusals = {}, {}
    for edge in traffic.net.edges.values():
        if not edge.aisle_approach or edge.control_group:
            continue
        holding, mouth = edge.a, edge.b
        aisle_edges = [candidate for candidate in outbound[mouth] if candidate.control_group]
        groups = {candidate.control_group for candidate in aisle_edges}
        if not groups:
            # An authored approach path can contain subdivisions upstream of its gate.
            continue
        feeder = inbound[holding][0] if len(inbound[holding]) == 1 else None
        reason = None
        if (edge.bidirectional or edge.id in traffic.following.edges or not feeder or feeder.bidirectional or feeder.control_group or
                feeder.id in traffic.following.edges or outbound[holding] != [edge] or
                set(feeder.allowed_modes) != {"forklift"} or set(edge.allowed_modes) != {"forklift"} or
                holding in traffic.control_points or traffic.net.nodes[holding].kind == "rack_access"):
            reason = "Use a dedicated one-way feeder and holding node outside the through route."
        elif len(groups) != 1 or not all(candidate.a == mouth for candidate in aisle_edges):
            reason = "The approach must lead to one controlled picking aisle."
        elif not profile or profile.get("missing") or profile.get("errors"):
            reason = "Assign a validated physical forklift profile."
        else:
            group = next(iter(groups))
            a, b, c = (traffic.net.nodes[node] for node in (feeder.a, holding, mouth))
            ax, ay, bx, by = b.x-a.x, b.y-a.y, c.x-b.x, c.y-b.y
            upstream, downstream = hypot(ax, ay), hypot(bx, by)
            clearance = max(traffic.min_separation_ft, profile["minimum_clearance_ft"])
            aisle_nodes = {n for candidate in traffic.net.edges.values() if candidate.control_group == group
                           and "forklift" in candidate.allowed_modes for n in (candidate.a, candidate.b)}
            exits = [candidate for node in aisle_nodes for candidate in outbound[node]
                     if candidate.control_group != group and (candidate.b if candidate.a == node else candidate.a) not in aisle_nodes]
            can_exit = {node for node in aisle_nodes if any(candidate in exits for candidate in outbound[node])}
            stack = list(can_exit)
            while stack:
                node = stack.pop()
                for candidate in inbound[node]:
                    upstream_node = candidate.a if candidate.b == node else candidate.b
                    if candidate.control_group == group and upstream_node not in can_exit:
                        can_exit.add(upstream_node)
                        stack.append(upstream_node)
            if traffic.gr[group].capacity != 1:
                reason = "Set this picking aisle to one forklift at a time."
            elif feeder.a in aisle_nodes:
                reason = "The holding pocket must be fed from outside the picking aisle."
            elif (ax*bx + ay*by <= 0 or abs(ax*by-ay*bx) > .001*upstream*downstream or
                  min(number(feeder.width_ft) or 0, number(edge.width_ft) or 0) < profile["loaded_width_ft"] or
                  abs(upstream-feeder.distance_ft) > .01 or abs(downstream-edge.distance_ft) > .01 or
                  upstream < profile["loaded_rear_ft"] + clearance or
                  downstream < max(profile["loaded_front_ft"], profile["loaded_rear_ft"]) + clearance):
                reason = "The straight holding pocket must fit the loaded envelope and clearance on both sides of its stop point."
            elif not exits or can_exit != aisle_nodes or any(candidate.control_group or candidate.distance_ft < profile["loaded_rear_ft"] + clearance
                                  for candidate in exits):
                reason = "Provide a separate aisle exit with enough space for the rear of the loaded vehicle to clear."
            else:
                approaches[edge.id] = {"group":group, "node":holding, "path":edge.aisle_approach}
        if reason:
            refusals[edge.id] = {"path":edge.aisle_approach, "reason":reason}
    checked = {value["path"] for value in (*approaches.values(), *refusals.values())}
    for edge in traffic.net.edges.values():
        if edge.aisle_approach and edge.aisle_approach not in checked:
            refusals[edge.id] = {"path":edge.aisle_approach,
                                 "reason":"Connect the directed approach to an entrance into a controlled picking aisle."}
            checked.add(edge.aisle_approach)
    return approaches, refusals
