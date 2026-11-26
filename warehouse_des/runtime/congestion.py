from __future__ import annotations
from collections import defaultdict
from .strategies import aisle_of

class SpatialCongestion:
    """Shared aisle occupancy model.

    Each active traversal increments aisle occupancy. Travel speed is reduced by
    occupancy, with optional forklift/pedestrian conflict penalty.
    """
    def __init__(self, cfg=None):
        cfg = cfg or {}
        self.enabled = bool(cfg.get("enabled", True))
        self.capacity = int(cfg.get("aisle_capacity", 2))
        self.per_extra = float(cfg.get("per_extra_multiplier", 0.30))
        self.max_multiplier = float(cfg.get("max_multiplier", 2.5))
        self.forklift_conflict_seconds = float(cfg.get("forklift_conflict_seconds", 8.0))
        self.occupancy = defaultdict(int)
        self.types = defaultdict(lambda: defaultdict(int))
        self.peak = defaultdict(int)

    def enter(self, location, actor_type="picker"):
        aisle = aisle_of(location)
        self.occupancy[aisle] += 1
        self.types[aisle][actor_type] += 1
        self.peak[aisle] = max(self.peak[aisle], self.occupancy[aisle])
        return aisle

    def multiplier(self, aisle, actor_type="picker"):
        if not self.enabled:
            return 1.0, 0.0
        occ = self.occupancy[aisle]
        extra = max(0, occ - self.capacity)
        mult = min(self.max_multiplier, 1.0 + extra * self.per_extra)
        conflict = 0.0
        if actor_type == "picker" and self.types[aisle].get("forklift", 0) > 0:
            conflict = self.forklift_conflict_seconds
        elif actor_type == "forklift" and self.types[aisle].get("picker", 0) > 0:
            conflict = self.forklift_conflict_seconds
        return mult, conflict

    def leave(self, aisle, actor_type="picker"):
        self.occupancy[aisle] = max(0, self.occupancy[aisle] - 1)
        self.types[aisle][actor_type] = max(0, self.types[aisle][actor_type] - 1)
