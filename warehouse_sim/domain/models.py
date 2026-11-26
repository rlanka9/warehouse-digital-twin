from dataclasses import dataclass, field
from typing import Any

@dataclass
class Delivery:
    id: str
    release_time: float
    task_ids: list[str] = field(default_factory=list)
    priority: int = 100
    attributes: dict[str, Any] = field(default_factory=dict)

@dataclass
class PickTask:
    id: str
    delivery_id: str
    location: str
    aisle: str
    material: str = ""
    quantity: float = 1.0
    priority: int = 100
    release_time: float = 0.0
    state: str = "PLANNED"
    assigned_resource: str | None = None
    assigned_at: float | None = None
    completed_at: float | None = None

@dataclass
class PickingResource:
    id: str
    equipment_id: str
    location: str = "PICKERS"
    base_speed_ft_s: float = 4.0
    efficiency: float = 1.0
    base_pick_seconds: float = 12.0
    confirm_seconds: float = 4.0
    align_seconds: float = 4.0
    level_seconds: float = 2.5
    drop_seconds: float = 18.0
    state: str = "IDLE"
    current_task: str | None = None
    distance_ft: float = 0.0
    busy_minutes: float = 0.0
    idle_minutes: float = 0.0
    tasks_completed: int = 0

    @property
    def effective_speed_ft_s(self):
        return self.base_speed_ft_s * max(0.01, self.efficiency)

    def effective_seconds(self, base_seconds: float):
        return float(base_seconds) / max(0.01, self.efficiency)
