from __future__ import annotations
from .base import RoutingStrategy, PickingStrategy, DispatchStrategy

class FixedDistanceRouting(RoutingStrategy):
    name = "fixed_distance"

    def distance(self, entity, step, context):
        return float(step.config.get("distance_ft", 0.0))

class DistanceTableRouting(RoutingStrategy):
    name = "distance_table"

    def distance(self, entity, step, context):
        key = step.config.get("distance_key")
        return float(context.get("distances", {}).get(key, step.config.get("distance_ft", 0.0)))

class AsListedPicking(PickingStrategy):
    name = "as_listed"

    def order_stops(self, stops, entity, context):
        return list(stops)

class ReversePicking(PickingStrategy):
    name = "reverse"

    def order_stops(self, stops, entity, context):
        return list(reversed(stops))

class FIFODispatch(DispatchStrategy):
    name = "fifo"

    def select(self, candidates, entity, context):
        return candidates[0] if candidates else None
