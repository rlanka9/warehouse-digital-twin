from dataclasses import dataclass, field
from collections import defaultdict
import heapq
import math
import re


@dataclass
class Node:
    id: str
    kind: str = "waypoint"
    capacity: int = 999
    x: float = 0
    y: float = 0
    zone: str | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class Edge:
    id: str
    a: str
    b: str
    distance_ft: float
    capacity: int = 2
    bidirectional: bool = True
    speed_limit_ft_s: float | None = None
    allowed_modes: tuple[str, ...] = ("picker", "forklift", "agv")
    control_group: str | None = None
    control_capacity: int = 1
    control_clearance_s: float = 0.0
    physical_aisle_id: str | None = None
    occupancy: dict = field(default_factory=dict)
    width_ft: float | None = None
    aisle_approach: str | None = None


class WarehouseNetwork:
    def __init__(self):
        self.nodes = {}
        self.edges = {}
        self.adj = defaultdict(list)
        self.aliases = defaultdict(list)
        self.logical_anchors = {}
        # Static shortest-path cache. Dynamic-routing calls (penalty != None) bypass it.
        self._path_cache = {}
        self.path_cache_hits = 0
        self.path_cache_misses = 0

    @classmethod
    def from_dict(cls, d):
        n = cls()

        for x in d.get("nodes", []):
            node = Node(**x)
            n.nodes[node.id] = node
            n._index_aliases(node)

        n._index_logical_anchors()

        for x in d.get("edges", []):
            x = dict(x)
            if isinstance(x.get("allowed_modes"), list):
                x["allowed_modes"] = tuple(x["allowed_modes"])

            e = Edge(**x)
            n.edges[e.id] = e
            n.adj[e.a].append((e.b, e.id))
            if e.bidirectional:
                n.adj[e.b].append((e.a, e.id))

        return n

    def _add_alias(self, alias, node_id):
        if alias is None:
            return
        alias = str(alias).strip()
        if not alias:
            return

        key = alias.upper()
        if node_id not in self.aliases[key]:
            self.aliases[key].append(node_id)

    def _index_aliases(self, node):
        node_id = str(node.id)
        metadata = node.metadata or {}

        self._add_alias(node_id, node_id)

        parts = node_id.split("::")
        if parts:
            self._add_alias(parts[-1], node_id)

        m = re.search(r"([A-Z][A-Z0-9_-]*\d[A-Z0-9_-]*)$", node_id.upper())
        if m:
            self._add_alias(m.group(1), node_id)

        warehouse = str(metadata.get("warehouse", "") or metadata.get("LGNUM", "")).strip()
        storage_type = str(
            metadata.get("storage_type", "")
            or metadata.get("VLTYP", "")
            or metadata.get("LGTYP", "")
        ).strip()
        storage_bin = str(
            metadata.get("storage_bin", "")
            or metadata.get("VLPLA", "")
            or metadata.get("LGPLA", "")
            or metadata.get("bin", "")
        ).strip()

        if storage_bin:
            self._add_alias(storage_bin, node_id)
        if storage_type and storage_bin:
            self._add_alias(f"{storage_type}/{storage_bin}", node_id)
        if warehouse and storage_type and storage_bin:
            self._add_alias(f"{warehouse}/{storage_type}/{storage_bin}", node_id)
            self._add_alias(f"BIN::{warehouse}::{storage_type}::{storage_bin}", node_id)

        for key in ("location", "location_id", "aisle_id", "zone_id", "name"):
            value = metadata.get(key)
            if value not in (None, ""):
                self._add_alias(value, node_id)

    def _index_logical_anchors(self):
        shipping_nodes = [
            node_id
            for node_id in self.nodes
            if str(node_id).upper().startswith("SHIPPING::")
        ]

        if len(shipping_nodes) == 1:
            anchor = shipping_nodes[0]
            for logical_name in ("DISPATCH", "STAGE", "SHIPPING"):
                self._add_alias(logical_name, anchor)
                self.logical_anchors[logical_name] = anchor

    def resolve_location(self, location, strict=True):
        s = str(location).strip()

        if s in self.nodes:
            return s

        hits = list(dict.fromkeys(self.aliases.get(s.upper(), [])))

        if len(hits) == 1:
            return hits[0]

        if len(hits) > 1:
            canonical_shipping = [
                x for x in hits
                if str(x).upper().startswith("SHIPPING::")
            ]
            if len(canonical_shipping) == 1:
                return canonical_shipping[0]

            bins = [
                x for x in hits
                if self.nodes[x].kind == "bin"
                or str(x).upper().startswith("BIN::")
            ]
            if len(bins) == 1:
                return bins[0]

            canonical_bins = [
                x for x in bins
                if str(x).upper().startswith("BIN::")
            ]
            if len(canonical_bins) == 1:
                return canonical_bins[0]

            if strict:
                raise ValueError(f"Ambiguous physical location '{location}': {hits[:8]}")

        if strict:
            raise KeyError(f"Physical location '{location}' is not mapped to the warehouse graph")

        return None

    def shortest_path(self, start, end, mode="picker", penalty=None):
        start = self.resolve_location(start)
        end = self.resolve_location(end)

        if start == end:
            return [start], [], 0

        cache_key = (start, end, str(mode)) if penalty is None else None
        if cache_key is not None:
            cached = self._path_cache.get(cache_key)
            if cached is not None:
                self.path_cache_hits += 1
                ns, es, distance = cached
                return list(ns), list(es), distance
            self.path_cache_misses += 1

        q = [(0, start)]
        dist = {start: 0}
        prev = {}

        while q:
            d, u = heapq.heappop(q)
            if d != dist[u]:
                continue
            if u == end:
                break

            for v, eid in self.adj[u]:
                e = self.edges[eid]
                if mode not in e.allowed_modes:
                    continue

                nd = d + e.distance_ft + (penalty(eid, e) if penalty else 0)

                if nd < dist.get(v, math.inf):
                    dist[v] = nd
                    prev[v] = (u, eid)
                    heapq.heappush(q, (nd, v))

        if end not in dist:
            raise ValueError(f"No {mode} route {start}->{end}")

        ns = [end]
        es = []
        c = end

        while c != start:
            p, e = prev[c]
            ns.append(p)
            es.append(e)
            c = p

        ns.reverse()
        es.reverse()
        distance = sum(self.edges[e].distance_ft for e in es)
        if cache_key is not None:
            self._path_cache[cache_key] = (tuple(ns), tuple(es), distance)
        return ns, es, distance

    def clear_path_cache(self):
        self._path_cache.clear()
        self.path_cache_hits = 0
        self.path_cache_misses = 0

    def distance(self, start, end, mode="picker"):
        return self.shortest_path(start, end, mode)[2]

    def validate_locations(self, locations):
        missing = []
        ambiguous = []
        resolved = {}

        for loc in sorted(set(str(x) for x in locations if x not in (None, ""))):
            try:
                resolved[loc] = self.resolve_location(loc, strict=True)
            except KeyError:
                missing.append(loc)
            except ValueError:
                ambiguous.append(loc)

        return {
            "valid": not missing and not ambiguous,
            "resolved": resolved,
            "missing": missing,
            "ambiguous": ambiguous,
            "logical_anchors": dict(self.logical_anchors),
        }
