"""Physical bay ownership and idle repositioning for a simulation run."""

from collections import Counter, defaultdict
from math import atan2, degrees, hypot

from warehouse_des.parking import parking_shapes_overlap as _near_overlap


def validate_parking_bays(report, network, traffic):
    """Assess whether the existing straight access connector can execute a maneuver."""
    bays = report.get("compiled", [])
    results = {}
    if not bays or not network or not traffic:
        return results
    shapes = {bay["id"]: tuple(float(bay[key]) for key in
                               ("x_ft", "y_ft", "length_ft", "width_ft", "orientation_deg", "clearance_ft"))
              for bay in bays}
    dedicated = Counter(str(b.get("dedicated_resource_id") or "").strip().upper() for b in bays)
    protected = {node for corridor in traffic.following.edges.values() for node in corridor.coordinates}
    network_spans = {}
    incident_edges = defaultdict(list)
    for edge in network.edges.values():
        if not edge.id.startswith("PARKING::"):
            incident_edges[edge.a].append(edge)
            incident_edges[edge.b].append(edge)
            pair = tuple(sorted((edge.a, edge.b)))
            if pair not in network_spans:
                a, b = (network.nodes[node] for node in pair)
                if hypot(b.x-a.x, b.y-a.y) > .01:
                    network_spans[pair] = ((a.x+b.x)/2, (a.y+b.y)/2, hypot(b.x-a.x, b.y-a.y),
                                           0, degrees(atan2(b.y-a.y, b.x-a.x)), 0)
    approaches = {}
    for bay in bays:
        bid = bay["id"]
        errors = []
        modes, effective_clearance = {}, {}
        x, y, length, width, angle, clearance = shapes[bid]
        junction = network.nodes.get(bay["access_node_id"])
        connection = network.edges.get(bay["connection"]["id"])
        physical = network.nodes.get(bay["node_id"])
        incident = incident_edges[bay["access_node_id"]]
        if (not junction or not physical or not connection or not connection.bidirectional or
                physical.id == junction.id or {connection.a, connection.b} != {physical.id, junction.id} or
                not incident or connection.distance_ft <= 0 or
                abs(connection.distance_ft - hypot(junction.x-x, junction.y-y)) > .01 or
                hypot(physical.x-x, physical.y-y) > .01):
            errors.append("Parking connector is missing or does not match the executable geometry.")
        else:
            approach_angle = degrees(atan2(junction.y-y, junction.x-x))
            if abs((approach_angle-angle+90) % 180-90) > 1:
                errors.append("Align the bay length with its straight access connector.")
            if junction.id in protected or junction.kind == "rack_access" or any(
                    edge.control_group or edge.physical_aisle_id for edge in incident):
                errors.append("Use an access junction outside controlled aisles and active following sections.")
            approaches[bid] = ((x+junction.x)/2, (y+junction.y)/2, connection.distance_ft,
                               width, approach_angle, clearance)
        assignment = str(bay.get("dedicated_resource_id") or "").strip().upper()
        if assignment and dedicated[assignment] > 1:
            errors.append(f"{assignment} is dedicated to multiple bays.")
        for mode in bay["resource_types"]:
            profile = traffic.following.profile(mode) or {}
            fields = ("length_ft", "front_overhang_ft", "rear_overhang_ft", "width_ft", "loaded_front_ft",
                      "loaded_rear_ft", "loaded_width_ft")
            envelope = [profile.get(key) for key in fields]
            mode_errors = []
            if profile.get("travel_mode") != mode or None in envelope or any(
                    set(issue.get("fields", [])) & set(fields) for issue in profile.get("issues", [])):
                mode_errors.append(f"Configure a valid {mode} vehicle envelope in Physical resource profiles.")
            else:
                _, front, rear, vehicle_width, loaded_front, loaded_rear, loaded_width = envelope
                # Both the forward and backing position are bounded by the authored bay axis.
                reach = max(front, rear, loaded_front, loaded_rear)
                lateral = (width-max(vehicle_width, loaded_width))/2
                room = min(length/2-reach, lateral)
                effective_clearance[mode] = room
                if room + 1e-7 < clearance:
                    mode_errors.append("The operating vehicle envelope and clearance do not fit inside this bay.")
                if connection and connection.distance_ft + 1e-7 < length/2 + reach + clearance:
                    mode_errors.append("The access connector is too short for the vehicle to clear the bay.")
            modes[mode] = mode_errors
        if any(_near_overlap(shapes[bid], obstacle) for obstacle in report.get("obstacles", [])):
            errors.append("The bay overlaps a modeled rack or wall.")
        if any(_near_overlap(shapes[bid], span) for span in network_spans.values()):
            errors.append("The bay overlaps an executable travel path.")
        results[bid] = {"errors": errors, "mode_errors": modes, "effective_clearance_ft": effective_clearance}

    # The connector is a straight swept strip bounded by the authored bay width.
    # Overlap at a shared junction is serialized by that junction's traffic gate.
    for bid, approach in approaches.items():
        access = next(bay["access_node_id"] for bay in bays if bay["id"] == bid)
        if any(_near_overlap(approach, obstacle) for obstacle in report.get("obstacles", [])):
            results[bid]["errors"].append("Access crosses a modeled rack or wall.")
        if any(access not in ends and _near_overlap(approach, span) for ends, span in network_spans.items()):
            results[bid]["errors"].append("Access crosses the travel network outside its junction.")
        for other, shape in shapes.items():
            if other != bid and _near_overlap(approach, shape):
                results[bid]["errors"].append(f"Access crosses parking position {other}.")
    for index, bay in enumerate(bays):
        bid = bay["id"]
        for other in bays[index+1:]:
            oid = other["id"]
            if (bid in approaches and oid in approaches and bay["access_node_id"] != other["access_node_id"]
                    and _near_overlap(approaches[bid], approaches[oid])):
                results[bid]["errors"].append(f"Access overlaps the approach to {oid}.")
                results[oid]["errors"].append(f"Access overlaps the approach to {bid}.")
    return results


class ParkingManager:
    def __init__(self, runtime):
        self.runtime = runtime
        self.report = runtime.cfg.get("parking") or {}
        self.strategy = self.report.get("idle_strategy", "STAY_AT_LAST_ELIGIBLE_LOCATION")
        self.bays = {bay["id"]: bay for bay in self.report.get("compiled", [])}
        self.validation = validate_parking_bays(self.report, runtime.network, runtime.traffic)
        self.by_edge = {}
        self.assignments = {}
        self.initialized = []
        self.unallocated = {}
        self.state = {bid: ("AVAILABLE" if not row["errors"] and any(not e for e in row["mode_errors"].values())
                            else "DISABLED") for bid, row in self.validation.items()}
        self.owners = {}
        self.parked_since = {}
        self.returning = set()
        self.waiting_since = {}
        self.metrics = Counter()
        self.errors = {}
        self.eligible_resources = 0
        self.fleet = {}

    def initialize(self, workers):
        self.fleet = dict(Counter(worker.worker_type for worker in workers))
        if not self.report.get("positions"):
            return
        dedicated = {bid: str(bay.get("dedicated_resource_id") or "").strip().upper()
                     for bid, bay in self.bays.items()}
        for bid, bay in self.bays.items():
            self.by_edge[bay["connection"]["id"]] = bay
            if self.state.get(bid) == "AVAILABLE":
                self.runtime.traffic.register_parking_connection(bay["connection"]["id"], bay["access_node_id"])
        eligible = defaultdict(list)
        for worker in sorted(workers, key=lambda w: w.id):
            for bid in sorted(self.bays):
                if (self.state.get(bid) != "AVAILABLE" or dedicated[bid] not in ("", worker.id.upper()) or
                        self.validation[bid]["mode_errors"].get(worker.worker_type) != []):
                    continue
                eligible[worker.id].append(bid)
            choices = eligible[worker.id]
            assigned = next((bid for bid in choices if dedicated[bid]), None)
            if assigned:
                self.assignments[worker.id] = assigned
        self.eligible_resources = sum(bool(bids) for bids in eligible.values())

        claims = {bid: wid for wid, bid in self.assignments.items()}
        def allocate(wid, seen):
            choices = sorted((bid for bid in eligible[wid] if not dedicated[bid]), key=lambda bid: bid in claims)
            for bid in choices:
                if bid in seen:
                    continue
                seen.add(bid)
                if bid not in claims or allocate(claims[bid], seen):
                    claims[bid] = wid
                    return True
            return False

        for worker in sorted(workers, key=lambda w: w.id):
            if worker.id not in self.assignments:
                allocate(worker.id, set())
        self.assignments = {wid: bid for bid, wid in claims.items()}
        for worker in workers:
            bid = self.assignments.get(worker.id)
            if bid is None:
                self.unallocated[worker.id] = "No unused compatible bay. Resource uses the normal dispatch start."
                continue
            worker.location = self.bays[bid]["node_id"]
            self.initialized.append(worker.id)
            self.arrive(worker, bid, "PARKING_INITIALIZED")

    def destination(self, bay):
        return {"destination_type": "PARKING", "destination_id": bay["id"],
                "destination_label": bay.get("name") or bay["id"], "destination_node_id": bay["node_id"],
                "destination_x": float(bay["x_ft"]), "destination_y": float(bay["y_ft"])}

    def event(self, kind, worker, bid, **details):
        bay = self.bays[bid]
        self.runtime.emit(kind, worker_id=worker.id, parking_id=bid, parking_state=self.state[bid],
                          parking_owner=self.owners.get(bid), node_id=bay["node_id"],
                          orientation_deg=float(bay["orientation_deg"]), **details)

    def arrive(self, worker, bid, kind):
        self.state[bid] = "OCCUPIED"
        self.owners[bid] = worker.id
        self.parked_since[worker.id] = self.runtime.env.now
        worker.execution_state = "PARKED"
        self.event(kind, worker, bid, operational_destination=self.destination(self.bays[bid]))

    def reserve(self, worker, bid):
        if self.assignments.get(worker.id) != bid or self.state.get(bid) != "AVAILABLE":
            self.metrics["occupancy_conflicts"] += 1
            self.errors[worker.id] = f"Home bay {bid} is unavailable."
            self.event("PARKING_ERROR", worker, bid, reason=self.errors[worker.id])
            return False
        self.state[bid] = "RESERVED"
        self.owners[bid] = worker.id
        self.event("PARKING_RESERVED", worker, bid)
        return True

    def check_connector(self, worker, bay, source):
        bid = bay["id"]
        expected = "OCCUPIED" if source == bay["node_id"] else "RESERVED"
        if self.state[bid] != expected or self.owners.get(bid) != worker.id:
            self.metrics["occupancy_conflicts"] += 1
            raise RuntimeError(f"{worker.id} has no {expected} permission at parking bay {bid}")

    def movement_event(self, kind, data):
        wid = data.get("worker_id")
        if kind in {"ORCHESTRATOR_JOB_ASSIGNED", "TRANSPORT_ASSIGNED"}:
            self.end_parked_idle(wid)
        bid = data.get("parking_id")
        related_bay = bid or data.get("parking_approach_id")
        if not related_bay:
            return
        if kind == "JUNCTION_WAIT_BEGIN":
            self.waiting_since[wid] = (related_bay, self.runtime.env.now, data.get("current_owner"))
        if bid and kind == "EDGE_ENTER" and data["from_node"] == self.bays[bid]["node_id"]:
            self.end_parked_idle(wid)
            self.state[bid] = "RELEASING"
        if kind == "EDGE_ENTER":
            pending = self.waiting_since.pop(wid, None)
            if pending:
                self.metrics["parking_access_wait_minutes"] += self.runtime.env.now-pending[1]
            if bid:
                data["parking_state"] = self.state[bid]
                data["parking_owner"] = self.owners.get(bid)
                data["orientation_deg"] = float(self.bays[bid]["orientation_deg"])

    def end_parked_idle(self, wid):
        if wid in self.parked_since:
            self.metrics["parked_idle_minutes"] += self.runtime.env.now-self.parked_since.pop(wid)

    def finish_connector(self, worker, bay, source, edge_id):
        bid = bay["id"]
        if source == bay["node_id"]:
            self.state[bid] = "AVAILABLE"
            self.owners.pop(bid)
            self.metrics["departures"] += 1
            self.event("PARKING_DEPARTED", worker, bid, edge_id=edge_id)

    def home(self, worker):
        return self.bays.get(self.assignments.get(worker.id))

    def snapshot(self):
        bays = [{**row, "state": self.state.get(row["id"], "DISABLED"),
                 "resource_id": self.owners.get(row["id"]), "execution_validation": self.validation.get(row["id"])}
                for row in self.report.get("positions", [])]
        counts = Counter(row["state"] for row in bays)
        now = self.runtime.env.now
        metrics = dict(self.metrics)
        metrics["parked_idle_minutes"] = metrics.get("parked_idle_minutes", 0) + sum(
            now-start for start in self.parked_since.values())
        return {"idle_strategy": self.strategy, "positions": bays,
                "counts": {state: counts[state] for state in ("AVAILABLE", "RESERVED", "OCCUPIED", "RELEASING", "DISABLED")},
                "compiled_physical_nodes": len(self.bays), "assignments": dict(self.assignments),
                "configured_positions": len(bays), "allocated_positions": len(self.assignments),
                "eligible_resources": self.eligible_resources, "fleet": dict(self.fleet),
                "duplicate_allocation_violations": len(self.assignments)-len(set(self.assignments.values())),
                "initialized_parked_resources": list(self.initialized), "unallocated_resources": dict(self.unallocated),
                "returning_resources": sorted(self.returning), "errors": dict(self.errors), "metrics": metrics,
                "waiting": {wid: {"parking_id": bid, "elapsed_seconds": (now-start)*60, "blocking_resource": owner}
                            for wid, (bid, start, owner) in self.waiting_since.items()}}
