from __future__ import annotations
from dataclasses import dataclass, field, asdict
from pathlib import Path
import yaml

VALID_PICKING = {"current","discrete_order","batch","cluster","zone","wave"}
VALID_SLOTTING = {"current","plan","optimized"}
VALID_CONFIDENCE = {"SAP_ACTUAL","PHYSICALLY_MEASURED","WAREHOUSE_CONFIRMED","INFERRED","ASSUMED"}

@dataclass
class ScenarioMeta:
    id: str
    name: str
    warehouse: str
    description: str = ""
    tags: list[str] = field(default_factory=list)

@dataclass
class DemandConfig:
    source: str = "historical"
    multiplier: float = 1.0
    date_from: str | None = None
    date_to: str | None = None

@dataclass
class PickingConfig:
    strategy: str = "current"
    batch_size: int = 1
    max_lines_per_trip: int = 9999
    picker_window_minutes: int = 30
    zone_assignment: dict[str,str] = field(default_factory=dict)

@dataclass
class ResourceConfig:
    pickers: int | None = None
    replenishment_operators: int | None = None
    forklifts: int | None = None
    amrs: int | None = None

@dataclass
class TravelConfig:
    walking_speed_ft_per_sec: float = 4.0
    trip_factor: float = 1.0
    congestion_enabled: bool = False
    congestion_penalty_pct: float = 0.0

@dataclass
class SlottingConfig:
    mode: str = "current"
    plan_path: str | None = None
    max_moves: int | None = None

@dataclass
class ReplenishmentConfig:
    enabled: bool = False
    reorder_fraction: float = 0.25
    forward_days_supply: float = 2.0

@dataclass
class SimulationConfig:
    random_seed: int = 42
    repetitions: int = 1
    strict_validation: bool = True

@dataclass
class CalibrationConfig:
    geometry_status: str = "INFERRED"
    aisle_dimensions_status: str = "ASSUMED"
    travel_speed_status: str = "ASSUMED"
    bin_parser_status: str = "INFERRED"
    shipping_location_status: str = "ASSUMED"
    mezzanine_status: str = "ASSUMED"

@dataclass
class Scenario:
    scenario: ScenarioMeta
    demand: DemandConfig = field(default_factory=DemandConfig)
    picking: PickingConfig = field(default_factory=PickingConfig)
    resources: ResourceConfig = field(default_factory=ResourceConfig)
    travel: TravelConfig = field(default_factory=TravelConfig)
    slotting: SlottingConfig = field(default_factory=SlottingConfig)
    replenishment: ReplenishmentConfig = field(default_factory=ReplenishmentConfig)
    simulation: SimulationConfig = field(default_factory=SimulationConfig)
    calibration: CalibrationConfig = field(default_factory=CalibrationConfig)

    def to_dict(self):
        return asdict(self)

class ScenarioValidationError(ValueError):
    pass

def _section(payload, name):
    value = payload.get(name, {}) or {}
    if not isinstance(value, dict):
        raise ScenarioValidationError(f"Section '{name}' must be a YAML object.")
    return value

def validate_scenario(s):
    errors, warnings = [], []
    if s.demand.multiplier <= 0:
        errors.append("demand.multiplier must be > 0")
    if s.picking.strategy not in VALID_PICKING:
        errors.append("invalid picking.strategy")
    if s.picking.batch_size < 1:
        errors.append("picking.batch_size must be >= 1")
    if s.travel.walking_speed_ft_per_sec <= 0:
        errors.append("walking speed must be > 0")
    if s.slotting.mode not in VALID_SLOTTING:
        errors.append("invalid slotting.mode")
    if s.slotting.mode == "plan" and not s.slotting.plan_path:
        errors.append("slotting.plan_path required when mode=plan")
    if not 0 < s.replenishment.reorder_fraction < 1:
        errors.append("replenishment.reorder_fraction must be between 0 and 1")
    for k,v in asdict(s.calibration).items():
        if v not in VALID_CONFIDENCE:
            errors.append(f"invalid calibration.{k}: {v}")
    if s.picking.strategy in {"batch","cluster"} and s.picking.batch_size == 1:
        warnings.append("batch/cluster strategy has batch_size=1")
    if all(v in {"INFERRED","ASSUMED"} for v in asdict(s.calibration).values()):
        warnings.append("all physical calibration inputs are inferred/assumed")
    if errors:
        raise ScenarioValidationError("\n".join(errors))
    return warnings

def load_scenario(path):
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    meta = _section(payload,"scenario")
    for req in ("id","name","warehouse"):
        if not meta.get(req):
            raise ScenarioValidationError(f"scenario.{req} is required")
    s = Scenario(
        scenario=ScenarioMeta(**meta),
        demand=DemandConfig(**_section(payload,"demand")),
        picking=PickingConfig(**_section(payload,"picking")),
        resources=ResourceConfig(**_section(payload,"resources")),
        travel=TravelConfig(**_section(payload,"travel")),
        slotting=SlottingConfig(**_section(payload,"slotting")),
        replenishment=ReplenishmentConfig(**_section(payload,"replenishment")),
        simulation=SimulationConfig(**_section(payload,"simulation")),
        calibration=CalibrationConfig(**_section(payload,"calibration")),
    )
    validate_scenario(s)
    return s

def scenario_summary(s):
    return {
        "id": s.scenario.id,
        "name": s.scenario.name,
        "warehouse": s.scenario.warehouse,
        "description": s.scenario.description,
        "demand_multiplier": s.demand.multiplier,
        "picking_strategy": s.picking.strategy,
        "slotting_mode": s.slotting.mode,
        "replenishment_enabled": s.replenishment.enabled,
        "resources": asdict(s.resources),
        "calibration": asdict(s.calibration),
        "warnings": validate_scenario(s),
    }
