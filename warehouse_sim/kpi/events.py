from dataclasses import dataclass, asdict

@dataclass(frozen=True)
class SimulationEvent:
    time_min: float
    event_type: str
    resource_id: str | None = None
    task_id: str | None = None
    delivery_id: str | None = None
    location: str | None = None
    details: dict | None = None

class EventStore:
    def __init__(self): self.events=[]
    def emit(self, time_min, event_type, **kwargs):
        e=SimulationEvent(round(float(time_min),6), event_type, **kwargs); self.events.append(e); return e
    def rows(self): return [asdict(e) for e in self.events]
    def count(self, event_type): return sum(e.event_type==event_type for e in self.events)
