from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import yaml

@dataclass
class Step:
    id: str
    type: str
    config: dict = field(default_factory=dict)

@dataclass
class ProcessModel:
    name: str
    entity_type: str
    steps: list[Step]
    step_index: dict[str, int] = field(init=False)

    def __post_init__(self):
        self.step_index = {}
        for i, step in enumerate(self.steps):
            if step.id in self.step_index:
                raise ValueError(f"Duplicate step id: {step.id}")
            self.step_index[step.id] = i

    def index_of(self, step_id):
        if step_id not in self.step_index:
            raise KeyError(f"Unknown step id '{step_id}' in process '{self.name}'")
        return self.step_index[step_id]

    @classmethod
    def from_dict(cls, raw):
        p = raw["process"]
        steps = []
        for i, s in enumerate(p["steps"], 1):
            c = dict(s)
            sid = c.pop("id", f"step_{i}")
            typ = c.pop("type")
            steps.append(Step(sid, typ, c))
        return cls(p["name"], p.get("entity_type", "order"), steps)

    @classmethod
    def from_yaml(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(yaml.safe_load(f))

class ProcessLibrary:
    def __init__(self, base_dir):
        self.base_dir = Path(base_dir)
        self.cache = {}

    def load(self, ref):
        path = (self.base_dir / ref).resolve()
        key = str(path)
        if key not in self.cache:
            self.cache[key] = ProcessModel.from_yaml(path)
        return self.cache[key]
