from pathlib import Path
import argparse,json,sys,pandas as pd
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from padc_app.simulation.replenishment_engine import evaluate_replenishment
def main():
 p=argparse.ArgumentParser();p.add_argument("--ltap",required=True);p.add_argument("--lane-graph",required=True);p.add_argument("--bin-map",required=True);p.add_argument("--slotting-dir",required=True);p.add_argument("--config",required=True);p.add_argument("--output-dir",required=True);a=p.parse_args()
 out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True);sd=Path(a.slotting_dir);rows=[]
 for size in [10,25,50]:
  moves=sd/f"scenario_top_{size}.csv"
  if not moves.exists():continue
  s,d=evaluate_replenishment(a.ltap,a.lane_graph,a.bin_map,moves,a.config)
  od=out/f"top_{size}";od.mkdir(parents=True,exist_ok=True)
  d.to_csv(od/"replenishment_detail.csv",index=False)
  (od/"replenishment_summary.json").write_text(json.dumps(s,indent=2),encoding="utf-8")
  rows.append({"scenario":f"Top {size}",**s})
 comp=pd.DataFrame(rows);comp.to_csv(out/"replenishment_scenario_comparison.csv",index=False)
 (out/"replenishment_scenario_comparison.json").write_text(comp.to_json(orient="records",indent=2),encoding="utf-8")
 print(comp.to_json(orient="records",indent=2))
if __name__=="__main__":main()
