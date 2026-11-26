class DistanceRouter:
    """Small deterministic router for the v0.22 vertical slice.
    Production PA2 graph adapters can implement the same distance/route contract.
    """
    def __init__(self, distances=None, default_ft=120.0):
        self.distances=distances or {}; self.default_ft=float(default_ft)
    def distance(self,a,b):
        if a==b:return 0.0
        return float(self.distances.get(f"{a}->{b}", self.distances.get(f"{b}->{a}", self.default_ft)))
    def route(self,a,b): return [a,b]
