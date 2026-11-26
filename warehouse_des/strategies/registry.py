from __future__ import annotations
from .builtin import FixedDistanceRouting, DistanceTableRouting, AsListedPicking, ReversePicking, FIFODispatch

class StrategyRegistry:
    def __init__(self):
        self._classes = {}
        self.register(FixedDistanceRouting)
        self.register(DistanceTableRouting)
        self.register(AsListedPicking)
        self.register(ReversePicking)
        self.register(FIFODispatch)

    def register(self, cls):
        self._classes[cls.name] = cls

    def create(self, name):
        if name not in self._classes:
            raise KeyError(f"Unknown strategy '{name}'. Available: {sorted(self._classes)}")
        return self._classes[name]()

    def available(self):
        return sorted(self._classes)

DEFAULT_REGISTRY = StrategyRegistry()
