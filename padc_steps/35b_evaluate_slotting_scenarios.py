from pathlib import Path
import argparse,json,sys
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from padc_app.simulation.inventory_scenario_engine import evaluate_scenario

def main():
    p=argparse.ArgumentParser(description="Stage 35B: Replay Top 10/25/50 slotting scenarios.")
    p.add_argument("--ltap",required=True);p.add_argument("--lane-graph",required=True)
    p.add_argument("--bin-map",required=True);p.add_argument("--scenario-dir",required=True)
    p.add_argument("--output-dir",required=True);a=p.parse_args()
    sd=Path(a.scenario_dir);out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True);results=[]
    for size in [10,25,50]:
        f=sd/f"scenario_top_{size}.csv"
        if not f.exists():continue
        target=out/f"top_{size}";target.mkdir(parents=True,exist_ok=True)
        s,d,m=evaluate_scenario(a.ltap,a.lane_graph,a.bin_map,f)
        d.to_csv(target/"scenario_event_detail.csv",index=False)
        m.to_csv(target/"scenario_by_material.csv",index=False)
        (target/"scenario_summary.json").write_text(json.dumps(s,indent=2),encoding="utf-8")
        results.append({"scenario":f"Top {size}",**s})
    comp=pd.DataFrame(results)
    comp.to_csv(out/"slotting_scenario_comparison.csv",index=False)
    summary={"scenarios_evaluated":len(results),"comparison":results}
    (out/"slotting_scenario_comparison.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
