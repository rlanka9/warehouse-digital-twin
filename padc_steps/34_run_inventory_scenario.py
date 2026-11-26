from pathlib import Path
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from padc_app.simulation.inventory_scenario_engine import evaluate_scenario
def main():
 p=argparse.ArgumentParser();p.add_argument("--ltap",required=True);p.add_argument("--lane-graph",required=True);p.add_argument("--bin-map",required=True);p.add_argument("--moves",required=True);p.add_argument("--output-dir",required=True);a=p.parse_args()
 s,d,m=evaluate_scenario(a.ltap,a.lane_graph,a.bin_map,a.moves);o=Path(a.output_dir);o.mkdir(parents=True,exist_ok=True)
 d.to_csv(o/"scenario_event_detail.csv",index=False);m.to_csv(o/"scenario_by_material.csv",index=False);(o/"scenario_summary.json").write_text(json.dumps(s,indent=2),encoding="utf-8");print(json.dumps(s,indent=2))
if __name__=="__main__":main()
