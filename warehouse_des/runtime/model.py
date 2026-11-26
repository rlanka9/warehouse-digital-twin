from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

@dataclass
class WarehouseOrder:
    id: str
    release_time: float
    stops: list[str]
    priority: int = 100
    due_time: float | None = None
    wave_id: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

@dataclass
class PickTask:
    id: str
    order_ids: list[str]
    stops: list[str]
    priority: int = 100
    wave_id: str | None = None
    zone: str | None = None
    created_at: float = 0.0
    assigned_at: float | None = None
    completed_at: float | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

@dataclass
class WorkerState:
    id: str
    worker_type: str = "picker"
    location: str = "DISPATCH"
    available: bool = True
    transport_available: bool = True
    tasks_completed: int = 0
    distance_ft: float = 0.0
    travel_minutes: float = 0.0
    pick_minutes: float = 0.0
    idle_minutes: float = 0.0
    current_job_id: str | None = None
    execution_state: str = "IDLE"
