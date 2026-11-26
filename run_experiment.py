import argparse,csv,copy,itertools
from pathlib import Path
from warehouse_des.scenarios.loader import load_scenario
from warehouse_des.process.model import ProcessModel
from warehouse_des.simulation import Simulation,generate
a=argparse.ArgumentParser();a.add_argument("--scenario",default="config/scenarios/baseline.yaml");a.add_argument("--output",default="results/staffing_sweep.csv");x=a.parse_args()
sp=Path(x.scenario);base=load_scenario(sp);pm=ProcessModel.from_yaml((sp.parent/base["process"]).resolve());rows=[]
for pickers,docks in itertools.product([8,10,12,14],[2,3,4]):
 c=copy.deepcopy(base);c["name"]=f"pickers={pickers}, docks={docks}";c["resources"]["picker"]["capacity"]=pickers;c["resources"]["dock"]["capacity"]=docks
 s=Simulation(c).run(pm,generate(c));rows.append({"pickers":pickers,"docks":docks,**s})
p=Path(x.output);p.parent.mkdir(parents=True,exist_ok=True)
with p.open("w",newline="",encoding="utf-8") as f:w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
print(f"Wrote {len(rows)} scenarios to {p}")
