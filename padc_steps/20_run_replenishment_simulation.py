from __future__ import annotations
from pathlib import Path
import argparse,json,sys
import networkx as nx,pandas as pd
PROJECT_ROOT=Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0,str(PROJECT_ROOT))
from padc_app.adapters.ltap import load_ltap
from padc_app.simulation.replenishment_simulator import ReplenishmentSimulator

def main():
    p=argparse.ArgumentParser(description="Stage 20: Replenishment simulation")
    p.add_argument("--ltap",required=True); p.add_argument("--graph",required=True); p.add_argument("--plan",required=True); p.add_argument("--warehouse",default="PA2")
    p.add_argument("--reorder-fraction",type=float,default=.25); p.add_argument("--output-dir",required=True); a=p.parse_args()
    plan=json.loads(Path(a.plan).read_text(encoding="utf-8")); rows,s=ReplenishmentSimulator(nx.read_graphml(a.graph),a.warehouse).simulate(load_ltap(a.ltap),plan,a.reorder_fraction)
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True); pd.DataFrame(rows).to_csv(out/"replenishment_results.csv",index=False); (out/"replenishment_summary.json").write_text(json.dumps(s,indent=2),encoding="utf-8")
    print(json.dumps(s,indent=2))
if __name__=="__main__": main()
