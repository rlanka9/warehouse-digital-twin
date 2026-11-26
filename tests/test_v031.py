from pathlib import Path
from warehouse_des.process.model import ProcessModel
from warehouse_des.simulation import Simulation, generate
from warehouse_des.scenarios.loader import load_scenario
from warehouse_des.strategies.registry import DEFAULT_REGISTRY

ROOT = Path(__file__).resolve().parents[1]

def test_strategy_registry():
    names = DEFAULT_REGISTRY.available()
    assert "fixed_distance" in names
    assert "fifo" in names
    assert "as_listed" in names

def test_branch_loop_subprocess():
    sp = ROOT / "config" / "scenarios" / "flexible_baseline.yaml"
    cfg = load_scenario(sp)
    cfg["demand"]["entities"] = 3
    cfg["demand"]["release_window_minutes"] = 1
    pp = (sp.parent / cfg["process"]).resolve()
    pm = ProcessModel.from_yaml(pp)
    sim = Simulation(cfg, process_base_dir=pp.parent)
    summary = sim.run(pm, generate(cfg))
    assert summary["entities_completed"] == 3
    # 3 entities * 3 pick stops = 9 pick subprocess executions
    starts = [x for x in sim.log if x["event"] == "SUBPROCESS_START"]
    assert len(starts) == 9

def test_decision_path_is_used():
    sp = ROOT / "config" / "scenarios" / "flexible_baseline.yaml"
    cfg = load_scenario(sp)
    cfg["demand"]["entities"] = 2
    cfg["demand"]["release_window_minutes"] = 0
    cfg["demand"]["exception_every"] = 2
    pp = (sp.parent / cfg["process"]).resolve()
    pm = ProcessModel.from_yaml(pp)
    sim = Simulation(cfg, process_base_dir=pp.parent)
    sim.run(pm, generate(cfg))
    decisions = [x for x in sim.log if x["event"] == "DECISION"]
    assert len(decisions) == 2
    assert any(x["result"] is True for x in decisions)
    assert any(x["result"] is False for x in decisions)
