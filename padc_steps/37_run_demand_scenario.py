from pathlib import Path
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from padc_app.simulation.scenario_engine import load_scenario,evaluate_demand_scenario

def main():
    p=argparse.ArgumentParser(description="Step 37: Run PA2 demand what-if scenario.")
    p.add_argument("--scenario",required=True)
    p.add_argument("--ltap",required=True)
    p.add_argument("--lane-graph",required=True)
    p.add_argument("--bin-map",required=True)
    p.add_argument("--output-dir",required=True)
    p.add_argument("--window-minutes",type=int,default=15)
    a=p.parse_args()
    s=load_scenario(a.scenario)
    summary,events,lane_total,lane_window=evaluate_demand_scenario(
        a.ltap,a.lane_graph,a.bin_map,s,a.window_minutes
    )
    out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True)
    events.to_csv(out/"scenario_events.csv",index=False)
    lane_total.to_csv(out/"scenario_lane_total.csv",index=False)
    lane_window.to_csv(out/"scenario_lane_window.csv",index=False)
    (out/"scenario_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
