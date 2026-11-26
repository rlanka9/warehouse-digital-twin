from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
@dataclass
class ResourceRequirement:
    name: str
    quantity: int = 1
    optional: bool = False
@dataclass
class CostModel:
    labor_per_hour: float = 0.0
    equipment_per_hour: float = 0.0
    energy_per_hour: float = 0.0
    fixed_per_move: float = 0.0
@dataclass
class CongestionModel:
    enabled: bool = True
    mode: str = "utilization_multiplier"
    base_multiplier: float = 1.0
    utilization_factor: float = 0.50
    max_multiplier: float = 2.0
    def multiplier(self, utilization: float) -> float:
        if not self.enabled: return 1.0
        u=max(0.0,min(1.0,utilization))
        return min(self.max_multiplier,self.base_multiplier+self.utilization_factor*u)
@dataclass
class TravelProfile:
    name: str
    movement_type: str
    pattern: str
    distance_source: str = "manual"
    time_source: str = "calculated"
    speed_ft_per_sec: float = 4.0
    resources: list[ResourceRequirement] = field(default_factory=list)
    cost: CostModel = field(default_factory=CostModel)
    congestion: CongestionModel = field(default_factory=CongestionModel)
    metadata: dict[str, Any] = field(default_factory=dict)
    @classmethod
    def from_dict(cls,d):
        return cls(name=d['name'],movement_type=d.get('movement_type','manual'),pattern=d.get('pattern','point_to_point'),distance_source=d.get('distance_source','manual'),time_source=d.get('time_source','calculated'),speed_ft_per_sec=float(d.get('speed_ft_per_sec',4.0)),resources=[ResourceRequirement(**x) for x in d.get('resources',[])],cost=CostModel(**d.get('cost',{})),congestion=CongestionModel(**d.get('congestion',{})),metadata=d.get('metadata',{}))
