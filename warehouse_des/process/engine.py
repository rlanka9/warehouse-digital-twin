from __future__ import annotations
import operator, random
from warehouse_des.strategies.registry import DEFAULT_REGISTRY
from warehouse_des.travel import TravelProfile, TravelEngine

OPS = {
    "==": operator.eq, "!=": operator.ne,
    ">": operator.gt, ">=": operator.ge,
    "<": operator.lt, "<=": operator.le,
    "in": lambda a, b: a in b,
    "not_in": lambda a, b: a not in b,
}

class ProcessEngine:
    def __init__(self, env, resources, log, seed=42, context=None, process_library=None, strategy_registry=None):
        self.env = env
        self.resources = resources
        self.log = log
        self.rng = random.Random(seed)
        self.context = context or {}
        self.travel_profiles = {
            name: TravelProfile.from_dict({"name": name, **cfg})
            for name, cfg in self.context.get("travel_profiles", {}).items()
        }
        self.travel_engine = TravelEngine(self.env, self.resources, self.log, self.context)
        self.process_library = process_library
        self.registry = strategy_registry or DEFAULT_REGISTRY
        self._strategy_instances = {}

    def _strategy(self, name):
        strategy = self._strategy_instances.get(name)
        if strategy is None:
            strategy = self.registry.create(name)
            self._strategy_instances[name] = strategy
        return strategy

    def emit(self, entity, event, step_id, **extra):
        self.log.append({
            "time_min": round(self.env.now, 6),
            "entity_id": entity.id,
            "event": event,
            "step_id": step_id,
            **extra
        })

    def _duration(self, spec):
        if spec is None:
            return 0.0
        if isinstance(spec, (int, float)):
            return float(spec)
        if "fixed" in spec:
            return float(spec["fixed"])
        if "uniform" in spec:
            x = spec["uniform"]
            return self.rng.uniform(float(x["min"]), float(x["max"]))
        if "triangular" in spec:
            x = spec["triangular"]
            return self.rng.triangular(float(x["min"]), float(x["max"]), float(x["mode"]))
        if "normal" in spec:
            x = spec["normal"]
            return max(0.0, self.rng.gauss(float(x["mean"]), float(x["sd"])))
        raise ValueError(f"Unsupported duration spec: {spec}")

    def _value(self, entity, expr):
        if isinstance(expr, str) and expr.startswith("$"):
            key = expr[1:]
            if key == "current_location":
                return entity.current_location
            return entity.attributes.get(key)
        return expr

    def _eval_condition(self, entity, cfg):
        left = self._value(entity, cfg.get("left", f"${cfg.get('attribute')}"))
        right = self._value(entity, cfg.get("right", cfg.get("value")))
        op = OPS[cfg.get("operator", "==")]
        return op(left, right)

    def _run_model(self, entity, model, held):
        pc = 0
        loop_guard = 0

        while pc < len(model.steps):
            loop_guard += 1
            if loop_guard > int(self.context.get("max_process_steps", 10000)):
                raise RuntimeError(f"Process loop guard exceeded for entity {entity.id}")

            step = model.steps[pc]
            cfg = step.config
            typ = step.type
            self.emit(entity, "STEP_START", step.id, step_type=typ)

            next_pc = pc + 1

            if typ == "delay":
                duration = self._duration(cfg.get("duration", 0))
                if cfg.get("unit", "minutes") == "seconds":
                    duration /= 60.0
                yield self.env.timeout(duration)

            elif typ == "seize":
                rname = cfg["resource"]
                start = self.env.now
                req = yield self.resources[rname].request()
                held[rname] = req
                self.emit(entity, "RESOURCE_ACQUIRED", step.id,
                          resource=rname, wait_min=round(self.env.now - start, 6))

            elif typ == "release":
                rname = cfg["resource"]
                req = held.pop(rname, None)
                if req is not None:
                    self.resources[rname].release(req)
                self.emit(entity, "RESOURCE_RELEASED", step.id, resource=rname)

            elif typ == "travel":
                strategy_name = cfg.get("strategy", "fixed_distance")
                strategy = self._strategy(strategy_name)
                distance = float(strategy.distance(entity, step, self.context))
                speed = float(cfg.get("speed_ft_per_sec", self.context.get("walking_speed_ft_per_sec", 4.0)))
                minutes = distance / speed / 60.0 if speed > 0 else 0.0
                self.emit(entity, "TRAVEL_START", step.id, distance_ft=distance, strategy=strategy_name)
                yield self.env.timeout(minutes)
                entity.current_location = self._value(entity, cfg.get("to", entity.current_location))
                self.emit(entity, "TRAVEL_END", step.id, distance_ft=distance, strategy=strategy_name)

            elif typ == "set":
                entity.attributes[cfg["attribute"]] = self._value(entity, cfg.get("value"))

            elif typ == "increment":
                attr = cfg["attribute"]
                entity.attributes[attr] = entity.attributes.get(attr, 0) + cfg.get("by", 1)

            elif typ == "decision":
                result = self._eval_condition(entity, cfg)
                target = cfg["if_true"] if result else cfg.get("if_false")
                self.emit(entity, "DECISION", step.id, result=result, target=target)
                if target:
                    next_pc = model.index_of(target)

            elif typ == "goto":
                next_pc = model.index_of(cfg["target"])

            elif typ == "foreach":
                items = self._value(entity, cfg["items"]) or []
                cursor_attr = cfg.get("cursor_attribute", f"__cursor_{step.id}")
                cursor = int(entity.attributes.get(cursor_attr, 0))
                if cursor < len(items):
                    entity.attributes[cfg["item_attribute"]] = items[cursor]
                    entity.attributes[cursor_attr] = cursor + 1
                    self.emit(entity, "FOREACH_ITEM", step.id, index=cursor)
                    next_pc = model.index_of(cfg["body"])
                else:
                    entity.attributes.pop(cursor_attr, None)
                    next_pc = model.index_of(cfg["after"])

            elif typ == "subprocess":
                if not self.process_library:
                    raise RuntimeError("Subprocess requested but no ProcessLibrary configured")
                sub = self.process_library.load(cfg["process"])
                self.emit(entity, "SUBPROCESS_START", step.id, subprocess=sub.name)
                yield self.env.process(self._run_model(entity, sub, held))
                self.emit(entity, "SUBPROCESS_END", step.id, subprocess=sub.name)

            elif typ == "service":
                rname = cfg.get("resource")
                req = None
                if rname:
                    start = self.env.now
                    req = yield self.resources[rname].request()
                    self.emit(entity, "RESOURCE_ACQUIRED", step.id,
                              resource=rname, wait_min=round(self.env.now - start, 6))
                duration = self._duration(cfg.get("duration", 0))
                if cfg.get("unit", "minutes") == "seconds":
                    duration /= 60.0
                self.emit(entity, "SERVICE_START", step.id, resource=rname)
                yield self.env.timeout(duration)
                self.emit(entity, "SERVICE_END", step.id, resource=rname)
                if rname and req is not None:
                    self.resources[rname].release(req)
                    self.emit(entity, "RESOURCE_RELEASED", step.id, resource=rname)

            elif typ == "pick_tour":
                rname = cfg.get("resource", "picker")
                req = yield self.resources[rname].request()
                self.emit(entity, "RESOURCE_ACQUIRED", step.id, resource=rname)
                raw_stops = self._value(entity, cfg.get("stops", "$pick_stops")) or []
                strategy_name = cfg.get("picking_strategy", "as_listed")
                picking_strategy = self._strategy(strategy_name)
                stops = picking_strategy.order_stops(raw_stops, entity, self.context)
                profile_name = cfg.get("travel_profile")
                profile = self.travel_profiles.get(profile_name) if profile_name else None
                if profile is None:
                    profile = TravelProfile.from_dict({
                        "name": profile_name or "inline_picker_travel",
                        "movement_type": "manual", "pattern": "multi_stop_tour",
                        "speed_ft_per_sec": float(cfg.get("speed_ft_per_sec", 4.0)),
                        "resources": [],
                        "cost": {"labor_per_hour": float(cfg.get("labor_cost_per_hour",0)),
                                 "equipment_per_hour": float(cfg.get("equipment_cost_per_hour",0))},
                        "congestion": {"enabled": bool(cfg.get("congestion_enabled", False))}
                    })
                self.emit(entity, "PICK_TOUR_START", step.id, stops=len(stops), picking_strategy=strategy_name, travel_profile=profile.name)
                current = getattr(entity, "current_location", None) or cfg.get("start_location", "DISPATCH")
                total_cost=0.0; total_distance=0.0
                for idx, stop in enumerate(stops):
                    distance=float(cfg.get("distance_per_leg_ft",120))
                    observed_map=entity.attributes.get("observed_travel", {})
                    observed=observed_map.get(f"{current}->{stop}") or observed_map.get(stop)
                    result = yield from self.travel_engine.execute_segment(entity, profile, current, stop, distance, observed)
                    total_cost += result["operating_cost"]; total_distance += result["distance_ft"]
                    pick_duration=self._duration(cfg.get("pick_duration", {"fixed":12}))
                    if cfg.get("pick_unit","seconds") == "seconds": pick_duration /= 60.0
                    self.emit(entity,"PICK_START",step.id,stop=stop,stop_index=idx)
                    yield self.env.timeout(pick_duration)
                    self.emit(entity,"PICK_COMPLETE",step.id,stop=stop,stop_index=idx)
                    current=stop
                return_distance=float(cfg.get("return_distance_ft",0))
                if return_distance>0:
                    end_loc=cfg.get("return_to","STAGE")
                    observed_map=entity.attributes.get("observed_travel", {})
                    observed=observed_map.get(f"{current}->{end_loc}") or observed_map.get(end_loc)
                    result = yield from self.travel_engine.execute_segment(entity, profile, current, end_loc, return_distance, observed)
                    total_cost += result["operating_cost"]; total_distance += result["distance_ft"]
                self.emit(entity,"PICK_TOUR_END",step.id,stops=len(stops),total_distance_ft=round(total_distance,3),operating_cost=round(total_cost,4))
                self.resources[rname].release(req)
                self.emit(entity,"RESOURCE_RELEASED",step.id,resource=rname)

            elif typ == "complete":
                entity.completed_at = self.env.now
                self.emit(entity, "ENTITY_COMPLETE", step.id)

            else:
                raise ValueError(f"Unknown process step type: {typ}")

            self.emit(entity, "STEP_END", step.id, step_type=typ)
            pc = next_pc

    def run(self, entity, model):
        held = {}
        yield self.env.process(self._run_model(entity, model, held))
        # Defensive cleanup for resources left held because of a bad model.
        for rname, req in list(held.items()):
            self.resources[rname].release(req)
            self.emit(entity, "RESOURCE_AUTO_RELEASED", "", resource=rname)
