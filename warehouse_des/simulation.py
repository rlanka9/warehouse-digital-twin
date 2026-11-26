from __future__ import annotations
import random, csv, json
from pathlib import Path
from .core import Environment, Resource
from .model import Entity
from .process.engine import ProcessEngine
from .process.model import ProcessLibrary

class Simulation:
    def __init__(self, cfg, process_base_dir=None):
        self.cfg = cfg
        self.env = Environment()
        self.log = []
        self.resources = {
            n: Resource(self.env, x["capacity"], n)
            for n, x in cfg["resources"].items()
        }
        library = ProcessLibrary(process_base_dir) if process_base_dir else None
        self.engine = ProcessEngine(
            self.env, self.resources, self.log,
            cfg.get("seed", 42),
            context=cfg.get("context", {}),
            process_library=library
        )

    def one(self, entity, process_model, release):
        yield self.env.timeout(max(0, release - self.env.now))
        entity.created_at = self.env.now
        self.engine.emit(entity, "ENTITY_RELEASED", "")
        yield self.env.process(self.engine.run(entity, process_model))

    def run(self, process_model, entities):
        for e, t in entities:
            self.env.process(self.one(e, process_model, t))
        self.env.run()
        done = [e for e, _ in entities if e.completed_at is not None]
        cycles = [e.completed_at - e.created_at for e in done]
        return {
            "scenario": self.cfg["name"],
            "entities_completed": len(done),
            "simulation_end_minute": round(self.env.now, 3),
            "avg_cycle_minutes": round(sum(cycles) / len(cycles), 3) if cycles else 0,
        }

def generate(cfg):
    d = cfg["demand"]
    r = random.Random(cfg.get("seed", 42))
    entities = []
    stops = d.get("stops", ["BIN-A", "BIN-B", "BIN-C"])
    for i in range(d["entities"]):
        e = Entity(f"ORD-{i+1:05d}", attributes={
            "pick_stops": list(stops),
            "line_index": 0,
            "has_exception": (i % int(d.get("exception_every", 999999)) == 0) if d.get("exception_every") else False,
            "observed_travel": d.get("observed_travel", {}),
        })
        entities.append((e, r.uniform(0, d["release_window_minutes"])))
    return entities

def write_results(out, summary, log):
    p = Path(out)
    p.mkdir(parents=True, exist_ok=True)
    (p / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    fields = sorted({k for x in log for k in x})
    with open(p / "event_log.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(log)
