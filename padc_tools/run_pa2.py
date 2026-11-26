from __future__ import annotations
import argparse, json
from pathlib import Path
import yaml
from padc_replay_des.pa2 import load_pa2_orders
from padc_replay_des.simulation import WarehouseSimulation

p=argparse.ArgumentParser(description="Run PA2 historical workload through Warehouse DES v0.2")
p.add_argument("--root",default="work/PA2/20260101_20260801")
p.add_argument("--scenario",default="config/pa2_baseline.yaml")
p.add_argument("--ltak")
p.add_argument("--ltap")
p.add_argument("--graph")
p.add_argument("--output",default="results/pa2_baseline")
a=p.parse_args()
root=Path(a.root)
ltak=Path(a.ltak) if a.ltak else root/"raw"/"LTAK.csv"
ltap=Path(a.ltap) if a.ltap else root/"raw"/"LTAP.csv"
graph=Path(a.graph) if a.graph else root/"graph"/"warehouse_graph.graphml"
for x in (ltak,ltap,graph):
    if not x.exists(): raise SystemExit(f"Missing input: {x}")
cfg=yaml.safe_load(Path(a.scenario).read_text(encoding="utf-8"))
orders,report=load_pa2_orders(ltak,ltap,graph,warehouse=cfg.get("warehouse","PA2"),movement_types=cfg.get("workload",{}).get("movement_types"),source_types=cfg.get("workload",{}).get("source_types"))
if not orders: raise SystemExit("No routable PA2 outbound pick workload found.")
sim=WarehouseSimulation(cfg,orders); summary=sim.run(); out=Path(a.output); sim.write_results(out)
summary["input_report"]=report.__dict__
(out/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
print(json.dumps(summary,indent=2))
