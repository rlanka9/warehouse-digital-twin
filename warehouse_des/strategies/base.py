from __future__ import annotations
from abc import ABC, abstractmethod

class Strategy(ABC):
    name = "base"

class RoutingStrategy(Strategy):
    @abstractmethod
    def distance(self, entity, step, context) -> float:
        raise NotImplementedError

class PickingStrategy(Strategy):
    @abstractmethod
    def order_stops(self, stops, entity, context):
        raise NotImplementedError

class DispatchStrategy(Strategy):
    @abstractmethod
    def select(self, candidates, entity, context):
        raise NotImplementedError
