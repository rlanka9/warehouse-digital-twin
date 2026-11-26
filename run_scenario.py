import argparse, json
from pathlib import Path
from warehouse_des.scenarios.loader import load_scenario
from warehouse_des.process.model import ProcessModel
from warehouse_des.simulation import Simulation, generate, write_results

a = argparse.ArgumentParser()
a.add_argument("--scenario", default="config/scenarios/flexible_baseline.yaml")
a.add_argument("--output", default="results/run")
x = a.parse_args()

sp = Path(x.scenario)
cfg = load_scenario(sp)
process_path = (sp.parent / cfg["process"]).resolve()
pm = ProcessModel.from_yaml(process_path)

sim = Simulation(cfg, process_base_dir=process_path.parent)
summary = sim.run(pm, generate(cfg))
write_results(x.output, summary, sim.log)
print(json.dumps(summary, indent=2))
