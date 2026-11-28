"""Movement authority for straight, single-lane sections of a travel path."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from math import hypot, sqrt

from warehouse_des.core import Event, Resource
from warehouse_des.control_points import VEHICLE_MODES
from warehouse_des.physical.occupancy import FOLLOWING, number, required_clearance_ft

EPS = 1e-7
MAX_MOVE_FT = 24.0


def motion_progress(distance, accel, decel, peak, seconds):
    """Distance traveled within an acceleration, cruise and braking grant."""
    up, down = peak / accel, peak / decel
    ramp_distance = peak * (up + down) / 2
    cruise = max(0.0, (distance - ramp_distance) / peak)
    seconds = max(0.0, seconds)
    if seconds < up:
        return accel * seconds**2 / 2
    if seconds < up + cruise:
        return peak * (seconds - up / 2)
    remaining = max(0.0, up + cruise + down - seconds)
    return distance - decel * remaining**2 / 2


@dataclass
class Occupant:
    worker_id: str
    position: float
    front: float
    rear: float
    loaded: bool
    departure_minimum_ft: float = 0
    egress_ft: float = 0
    entrance_lease: tuple | None = None
    exit_lease: tuple | None = None
    exclusive: bool = False
    motion: tuple | None = None


@dataclass
class Corridor:
    id: str
    path_id: str
    coordinates: dict
    length: float
    changed: Event
    direction: int = 0
    occupants: dict = field(default_factory=dict)
    queue: deque = field(default_factory=deque)

    def notify(self):
        previous = self.changed
        self.changed = Event(previous.env)
        previous.succeed()


@dataclass
class DirectionLock:
    changed: Event
    direction: str | None = None
    members: dict = field(default_factory=dict)
    queue: deque = field(default_factory=deque)

    def notify(self):
        previous = self.changed
        self.changed = Event(previous.env)
        previous.succeed()


class Following:
    def __init__(self, traffic):
        self.traffic = traffic
        self.env = traffic.env
        self.edges = {}
        self.tails = {}
        self.directions = {}
        self.preclaims = {}
        self.entrances = {}
        self.minimum_gap = {}
        self.observed_gap = {}
        self.wait_minutes = defaultdict(float)
        self.moves = 0
        self._compile(traffic.net)

    def profile(self, mode):
        cfg = self.traffic.cfg
        return (cfg.get("physical_profiles") or {}).get((cfg.get("profile_by_mode") or {}).get(mode, mode))

    def report(self):
        configured = {edge.id: edge for edge in self.traffic.net.edges.values()
                      if edge.occupancy.get("authored") == FOLLOWING}
        profiles = self.traffic.cfg.get("physical_profiles") or {}
        def edge_status(edge):
            policy = edge.occupancy
            segment = self.traffic.segment_key[edge.id]
            corridor = self.edges.get(edge.id)
            owner = self.traffic.segment_owner.get(segment)
            assigned = {mode: (self.traffic.cfg.get("profile_by_mode") or {}).get(mode, mode)
                        for mode in edge.allowed_modes if mode in VEHICLE_MODES}
            occupants = list(corridor.occupants) if corridor else ([owner] if owner else [])
            return {**{key: policy.get(key) for key in
                       ("authored", "compiled", "enforced", "activation_rejection", "errors", "path_id", "graph_width_ft")},
                    "segment_id": segment, "from": edge.a, "to": edge.b, "length_ft": edge.distance_ft,
                    "assigned_profiles": assigned, "permitted_profiles": policy["policy"].get("resource_types") or [],
                    "corridor_id": corridor.id if corridor else None,
                    "section_length_ft": policy.get("section_length_ft"),
                    "required_space_ft": policy.get("required_space_ft"),
                    "direction": (self.directions[corridor.path_id].direction if corridor else
                                  self.traffic.segment_motion.get(segment, {}).get("to_node")),
                    "occupants": occupants,
                    "blocked_by": owner if self.traffic.segment_waiters[segment] else None,
                    "blocking_rule": "Exclusive physical segment" if self.traffic.segment_waiters[segment] else None}

        return {"wait_minutes": dict(self.wait_minutes), "minimum_clearance_ft": dict(self.minimum_gap),
                "minimum_observed_clearance_ft": dict(self.observed_gap),
                "movement_grants": self.moves,
                "profiles": profiles if configured else {},
                "edges": {edge_id: edge_status(edge) for edge_id, edge in configured.items()}}

    def _compile(self, network):
        """Split at real branches and bends, preserving coordinates across graph subdivisions."""
        adjacent = defaultdict(set)
        sections = defaultdict(dict)
        unsupported = set()
        for edge in network.edges.values():
            adjacent[edge.a].add(edge.b)
            adjacent[edge.b].add(edge.a)
            policy = edge.occupancy
            key = tuple(sorted((edge.a, edge.b)))
            if policy.get("compiled") == FOLLOWING and not edge.control_group and not edge.physical_aisle_id:
                path = policy.get("path_id") or "segment:" + "::".join(key)
                sections[path].setdefault(key, []).append(edge)
            else:
                unsupported.add(key)
        for path, segments in sections.items():
            usable = {}
            for key, edges in segments.items():
                policy = edges[0].occupancy["policy"]
                profiles = [self.profile(mode) for edge in edges for mode in edge.allowed_modes if mode in VEHICLE_MODES]
                width = number(policy.get("corridor_width_ft"))
                a, b = (network.nodes[n] for n in key)
                length = hypot(b.x - a.x, b.y - a.y)
                reason = None
                if key in unsupported:
                    reason = "Another directed edge on this segment is exclusive or controlled"
                elif not profiles or not width or not number(policy.get("max_speed_ft_s")):
                    reason = "No supported vehicle mode or positive corridor width and speed"
                elif any(not p or p.get("missing") or p.get("errors") for p in profiles):
                    reason = "Complete the physical profile assigned to every vehicle mode on this segment"
                elif any(p["id"] not in policy["resource_types"] for p in profiles):
                    reason = "Add the assigned physical profile to the path's permitted profile IDs"
                elif any(p["loaded_width_ft"] > width for p in profiles):
                    reason = "The assigned loaded envelope exceeds the corridor width"
                elif length < EPS or any(abs(e.distance_ft - length) > .01 for e in edges):
                    reason = "The edge lacks a positive straight span matching the mapped distance"
                if reason:
                    for edge in edges:
                        edge.occupancy["activation_rejection"] = reason
                    continue
                usable[key] = (edges, length, max(
                    p["loaded_front_ft"] + p["loaded_rear_ft"] +
                    2*max(self.traffic.min_separation_ft, p["minimum_clearance_ft"],
                          number(policy.get("clearance_ft"), zero=True) or 0)
                    for p in profiles))
            neighbors = defaultdict(set)
            for a, b in usable:
                neighbors[a].add(b)
                neighbors[b].add(a)

            def through(before, node, after):
                if (len(adjacent[node]) != 2 or node in self.traffic.control_points or
                        network.nodes[node].capacity < 999):
                    return False
                a, b, c = (network.nodes[n] for n in (before, node, after))
                ux, uy, vx, vy = b.x-a.x, b.y-a.y, c.x-b.x, c.y-b.y
                return ux*vx+uy*vy > 0 and abs(ux*vy-uy*vx) <= .001*hypot(ux,uy)*hypot(vx,vy)

            for start in sorted(neighbors):
                for first in sorted(neighbors[start]):
                    other = neighbors[start] - {first}
                    if len(other) == 1 and through(next(iter(other)), start, first):
                        continue
                    coordinates, pairs, length = {start: 0.0}, [], 0.0
                    a, b = start, first
                    while tuple(sorted((a, b))) in usable and b not in coordinates:
                        key = tuple(sorted((a, b)))
                        edges, span, envelope = usable[key]
                        pairs.append((key, edges, envelope))
                        length += span
                        coordinates[b] = length
                        onward = neighbors[b] - {a}
                        if len(onward) != 1 or not through(a, b, next(iter(onward))):
                            break
                        a, b = b, next(iter(onward))
                    if not pairs:
                        continue
                    for key, _, _ in pairs:
                        del usable[key]
                    required_space = max(envelope for _, _, envelope in pairs)
                    for _, edges, _ in pairs:
                        for edge in edges:
                            edge.occupancy.update(section_length_ft=length, required_space_ft=required_space)
                    if length <= required_space:
                        for _, edges, _ in pairs:
                            for edge in edges:
                                edge.occupancy["activation_rejection"] = (
                                    f"Only {length:.2f} ft between protected boundaries. "
                                    f"A loaded vehicle needs more than {required_space:.2f} ft to clear the entrance and stop before the holding line.")
                        continue
                    corridor = Corridor(f"{path}:{start}:{b}", path, coordinates, length, Event(self.env))
                    self.directions.setdefault(path, DirectionLock(Event(self.env)))
                    for _, edges, _ in pairs:
                        for edge in edges:
                            self.edges[edge.id] = corridor
                            directions = edge.occupancy["policy"].get("directions")
                            if directions in ("both", edge.occupancy.get("path_direction")):
                                edge.occupancy["enforced"] = FOLLOWING
                                edge.occupancy.pop("activation_rejection", None)
                            else:
                                edge.occupancy["activation_rejection"] = "Travel direction excluded from following"
                    # Protect both boundaries even when the original graph has no junction gate there.
                    for endpoint in (start, b):
                        if endpoint not in self.traffic.jr:
                            self.traffic.jr[endpoint] = Resource(self.env, 1, "JUNCTION::" + endpoint)

    def _state(self, corridor, entry, direction):
        leader = None
        for occupant in corridor.occupants.values():
            if occupant is entry:
                break
            leader = occupant
        if corridor.direction not in (0, direction):
            leader = None
        def position(occupant):
            if occupant.motion:
                start, distance, acceleration, braking, peak = occupant.motion
                return occupant.position + motion_progress(distance, acceleration, braking, peak,
                                                           (self.env.now-start)*60)
            return occupant.position
        center = position(leader)-position(entry) if leader else None
        return {"corridor_id": corridor.id, "direction": direction, "worker_id": entry.worker_id,
                "occupants": list(corridor.occupants), "leader_id": leader.worker_id if leader else None,
                "center_separation_ft": leader.position - entry.position if leader else None,
                "footprint_clearance_ft": leader.position - leader.rear - entry.position - entry.front if leader else None,
                "observed_center_separation_ft": center,
                "observed_clearance_ft": center - leader.rear - entry.front if leader else None,
                "front_ft": entry.front, "leader_rear_ft": leader.rear if leader else None,
                "loaded": entry.loaded}

    def _observe(self, corridor, entry, direction):
        state = self._state(corridor, entry, direction)
        gap = state["footprint_clearance_ft"]
        if gap is not None:
            self.minimum_gap[corridor.id] = min(gap, self.minimum_gap.get(corridor.id, gap))
            observed = state["observed_clearance_ft"]
            self.observed_gap[corridor.id] = min(observed, self.observed_gap.get(corridor.id, observed))
        return state

    def advance_egress(self, worker_id, distance, moving_corridor=None):
        for corridor, entry in self.tails.get(worker_id, ())[:]:
            if corridor is moving_corridor:
                continue
            entry.egress_ft += distance
            entry.position = corridor.length + entry.egress_ft
            if entry.egress_ft + EPS >= entry.rear + entry.departure_minimum_ft:
                self.tails[worker_id].remove((corridor, entry))
                self._exit(corridor, entry)
            corridor.notify()

    def _exit(self, corridor, entry):
        state = self._state(corridor, entry, corridor.direction)
        del corridor.occupants[entry.worker_id]
        self._release(entry.entrance_lease)
        self._release(entry.exit_lease)
        self.traffic.emit("FOLLOWING_EXIT", **state)
        lock = self.directions[corridor.path_id]
        lock.members[entry.worker_id] -= 1
        if lock.members[entry.worker_id] == 0:
            del lock.members[entry.worker_id]
        if not lock.members:
            lock.direction = None
        lock.notify()
        if not corridor.occupants:
            corridor.direction = 0
        corridor.notify()

    def _release(self, lease):
        if lease:
            node, req = lease
            self.traffic.junction_owner.pop(node, None)
            self.traffic.jr[node].release(req)

    def _junction(self, corridor, entry, direction, node):
        since = self.env.now
        jr = self.traffic.jr[node]
        if jr.users or jr.queue:
            self.traffic.emit("FOLLOWING_HOLD", **self._state(corridor, entry, direction),
                              reason="junction", node_id=node, current_owner=self.traffic.junction_owner.get(node))
        req = yield jr.request()
        self.traffic.junction_owner[node] = entry.worker_id
        if self.env.now > since:
            self._resume(entry.worker_id, "junction", since)
        return node, req

    def _direction(self, worker, corridor, direction, source):
        lock = self.directions[corridor.path_id]
        if worker.id not in lock.members:
            ticket = object()
            lock.queue.append(ticket)
            started = self.env.now
            if lock.queue[0] is not ticket or lock.direction not in (None, direction):
                self.traffic.emit("FOLLOWING_HOLD", worker_id=worker.id, reason="direction",
                                  corridor_id=corridor.id, wait_node=source, direction=lock.direction,
                                  occupants=list(lock.members))
            while lock.queue[0] is not ticket or lock.direction not in (None, direction):
                yield lock.changed
            lock.queue.popleft()
            lock.direction = direction
            lock.members[worker.id] = 0
            lock.notify()
            if self.env.now > started:
                self._resume(worker.id, "direction", started)
        elif lock.direction != direction:
            raise RuntimeError(f"Cannot reverse before the vehicle rear clears path {corridor.path_id}")
        lock.members[worker.id] += 1

    def preclaim_entrance(self, worker, next_id, entrance, waiting_node):
        edge = self.traffic.net.edges[next_id]
        corridor = self.edges[next_id]
        direction = self._path_direction(edge, entrance)
        yield from self._direction(worker, corridor, direction, waiting_node)
        self.preclaims[worker.id] = corridor

    @staticmethod
    def _path_direction(edge, source):
        direction = edge.occupancy.get("path_direction", "forward")
        if source != edge.a:
            return "forward" if direction == "reverse" else "reverse"
        return direction

    def travel(self, worker, edge, mode, requested, source, target, loaded, point):
        corridor = self.edges[edge.id]
        span = abs(corridor.coordinates[target] - corridor.coordinates[source])
        direction = 1 if corridor.coordinates[target] > corridor.coordinates[source] else -1
        coordinate = lambda node: corridor.coordinates[node] if direction > 0 else corridor.length-corridor.coordinates[node]
        begin, end = coordinate(source), coordinate(target)
        policy = edge.occupancy["policy"]
        profile = self.profile(mode)
        if not profile or profile.get("missing") or profile.get("errors") or mode not in VEHICLE_MODES:
            # Use the same direction lock even for a legacy traversal on an activated segment.
            return (yield from self._exclusive(worker, corridor, edge, mode, requested, source, target, loaded))
        loaded = loaded is not False
        exclusive = edge.occupancy["enforced"] != FOLLOWING
        front = profile["loaded_front_ft" if loaded else "front_overhang_ft"]
        rear = profile["loaded_rear_ft" if loaded else "rear_overhang_ft"]
        minimum = max(self.traffic.min_separation_ft, profile["minimum_clearance_ft"],
                      number(policy.get("clearance_ft"), zero=True) or 0)
        speed = min(requested, profile["max_speed_ft_s"], float(policy["max_speed_ft_s"]), edge.speed_limit_ft_s or requested)
        if point:
            approach = (point.get("approach_speed_mph", self.traffic.policies.get("approach_speed_mph", 0)) or 0) * 5280 / 3600
            if approach > 0:
                speed = min(speed, approach)
        delay, decel, accel = (profile[k] for k in ("response_delay_s", "service_decel_ft_s2", "accel_ft_s2"))
        required = required_clearance_ft(minimum, speed, delay, decel)
        start = self.env.now
        moving = 0.0
        entry = corridor.occupants.get(worker.id)
        if entry is None:
            entry = Occupant(worker.id, begin, front, rear, loaded, minimum, exclusive=exclusive)
            if self.preclaims.pop(worker.id, None) is not corridor:
                yield from self._direction(worker, corridor, self._path_direction(edge, source), source)
            ticket = object()
            corridor.queue.append(ticket)
            reason = None
            while True:
                tail = next(reversed(corridor.occupants.values()), None)
                cause = ("direction" if corridor.direction not in (0, direction) else "clearance")
                if (corridor.queue[0] is ticket and corridor.direction in (0, direction)
                        and (tail is None or not exclusive and not tail.exclusive
                             and tail.position - tail.rear - begin - front >= required + rear + minimum)):
                    break
                if reason is None:
                    reason = cause
                    self.traffic.emit("FOLLOWING_HOLD", **self._state(corridor, entry, direction), reason=reason, wait_node=source)
                yield corridor.changed
            corridor.queue.popleft()
            corridor.direction = direction
            corridor.occupants[worker.id] = entry
            self._resume(worker.id, reason, start)
            self.traffic.emit("FOLLOWING_ENTRY", **self._observe(corridor, entry, direction),
                              edge_id=edge.id, authored=edge.occupancy["authored"], enforced=edge.occupancy["enforced"])
            corridor.notify()
            entry.entrance_lease = self.entrances.pop(worker.id, None)
            if begin <= EPS and self.traffic.junction_owner.get(source) != worker.id:
                entry.entrance_lease = yield from self._junction(corridor, entry, direction, source)
        elif corridor.direction != direction:
            raise RuntimeError(f"Cannot reverse within an occupied following corridor: {corridor.id}")
        elif entry.loaded != loaded:
            raise RuntimeError(f"Cannot change the vehicle envelope inside following corridor: {corridor.id}")
        # A pose may wait only behind the holding line. Lock the protected
        # endpoint before granting any motion beyond it.
        junction = next(node for node in corridor.coordinates if coordinate(node) >= corridor.length-EPS)
        holding = corridor.length - front - minimum
        reason, waiting_since = None, None
        approach_emitted = False
        while entry.position < end-EPS:
            if entry.exit_lease is None and entry.position >= holding-EPS:
                entry.exit_lease = yield from self._junction(corridor, entry, direction, junction)
            state = self._observe(corridor, entry, direction)
            gap = state["footprint_clearance_ft"]
            if gap is not None and gap < minimum-EPS:
                self.traffic.emit("FOLLOWING_CLEARANCE_VIOLATION", **state, minimum_ft=minimum)
                raise RuntimeError(f"Following clearance invariant failed in {corridor.id}")
            limit = end if entry.exit_lease else min(end, holding)
            # Predecessor committed position is a lower bound throughout the
            # next motion, even if the predecessor stops immediately.
            if gap is not None:
                limit = min(limit, entry.position + gap - required)
            delta = min(MAX_MOVE_FT, limit-entry.position)
            if delta < 1 and (end-entry.position > 1 and holding-entry.position > 1 or delta <= EPS):
                if reason is None:
                    reason, waiting_since = "clearance", self.env.now
                    self.traffic.emit("FOLLOWING_HOLD", **state, reason=reason, authority_ft=limit)
                yield corridor.changed
                continue
            if reason:
                self._resume(worker.id, reason, waiting_since)
                reason = None
            peak = min(speed, sqrt(2*delta/(1/accel + 1/decel)))
            duration = delta/peak + peak/2*(1/accel + 1/decel)
            if point and not approach_emitted:
                self.traffic.emit("TRAFFIC_CONTROL_APPROACH", worker_id=worker.id, control_point_id=point["id"],
                                  node_id=target, rule_type="stop", approach_speed_mph=point.get("approach_speed_mph"),
                                  job_id=getattr(worker, "current_job_id", None))
                approach_emitted = True
            a, b = (self.traffic.net.nodes[n] for n in (source, target))
            def xy(position):
                q = (position-begin)/span
                return {"x": a.x+(b.x-a.x)*q, "y": a.y+(b.y-a.y)*q}
            destination = entry.position + delta
            self.traffic.emit("FOLLOWING_AUTHORITY", **state, edge_id=edge.id, authority_ft=destination,
                              stopping_space_ft=max(0, limit-entry.position), requested_speed_ft_s=requested,
                              permitted_speed_ft_s=peak, response_distance_ft=peak*delay,
                              braking_distance_ft=peak**2/(2*decel), required_clearance_ft=required,
                              minimum_clearance_ft=minimum, authored=edge.occupancy["authored"],
                              enforced=edge.occupancy["enforced"],
                              junction=junction if entry.exit_lease or end >= holding else None)
            if peak < speed-EPS:
                self.traffic.emit("FOLLOWING_SLOWDOWN", worker_id=worker.id, corridor_id=corridor.id,
                                  requested_speed_ft_s=speed, permitted_speed_ft_s=peak)
            self.moves += 1
            entry.motion = (self.env.now, delta, accel, decel, peak)
            self.traffic.emit("EDGE_ENTER", worker_id=worker.id, edge_id=edge.id, from_node=source, to_node=target,
                              start_min=self.env.now, end_min=self.env.now+duration/60, duration_sec=duration,
                              motion={"from": xy(entry.position), "to": xy(destination), "distance_ft": delta,
                                      "peak": peak, "accel": accel, "decel": decel})
            yield self.env.timeout(duration/60)
            entry.position = destination
            entry.motion = None
            moving += duration
            if entry.entrance_lease and entry.position >= entry.rear+minimum-EPS:
                self._release(entry.entrance_lease)
                entry.entrance_lease = None
            self._observe(corridor, entry, direction)
            self.advance_egress(worker.id, delta, moving_corridor=corridor)
            corridor.notify()
        dwell = float(point.get("stop_seconds", self.traffic.default_stop_seconds) or 0) if point else 0
        if dwell > 0:
            data = {"worker_id":worker.id, "control_point_id":point["id"], "node_id":target, "rule_type":"stop",
                    "job_id":getattr(worker,"current_job_id",None), "stop_seconds":dwell}
            self.traffic.emit("TRAFFIC_CONTROL_STOP_BEGIN", **data)
            yield self.env.timeout(dwell/60)
            self.traffic.policy_wait_minutes["STOP::"+str(point["id"])] += dwell/60
            self.traffic.policy_events["stop"] += 1
            self.traffic.emit("TRAFFIC_CONTROL_STOP_COMPLETE", **data)
        if point:
            self.traffic.control_activations[point["id"]] += 1
        if end >= corridor.length-EPS:
            self.tails.setdefault(worker.id, []).append((corridor, entry))
        self.traffic.emit("EDGE_EXIT", worker_id=worker.id, edge_id=edge.id, from_node=source, to_node=target)
        return moving, max(0, self.env.now-start-(moving+dwell)/60)

    def _resume(self, worker_id, reason, since):
        if reason:
            waited = self.env.now-since
            self.wait_minutes[reason] += waited
            self.traffic.emit("FOLLOWING_RESUME", worker_id=worker_id, reason=reason, wait_min=waited)

    def _exclusive(self, worker, corridor, edge, mode, speed, source, target, loaded):
        started = self.env.now
        ticket = object()
        corridor.queue.append(ticket)
        while corridor.occupants or corridor.direction or corridor.queue[0] is not ticket:
            yield corridor.changed
        corridor.queue.popleft()
        corridor.direction = 2
        try:
            seconds, wait = yield from self.traffic._legacy_edge(worker, edge.id, mode, speed, source, target, loaded=loaded)
            return seconds, wait + max(0, self.env.now-started-seconds/60-wait)
        finally:
            corridor.direction = 0
            corridor.notify()
