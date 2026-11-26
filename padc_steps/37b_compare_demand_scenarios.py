from pathlib import Path
import argparse,json,sys
import pandas as pd
import yaml
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from padc_app.simulation.scenario_engine import load_scenario,evaluate_demand_scenario

def write_scenario(path,name,mult):
    payload={"scenario":{
        "name":name,
        "description":f"Historical PA2 outbound replay at {mult:.0%} of baseline volume.",
        "random_seed":42,
        "physical_model_status":"ASSUMED_PRE_VISIT",
        "demand":{"volume_multiplier":mult,"sampling_mode":"bootstrap"},
        "travel":{"walking_speed_ft_per_sec":4.0,"pick_handling_seconds":12,"confirmation_seconds":4},
        "labor":{"picker_count":None},
        "pack":{"stations":5},
    }}
    path.write_text(yaml.safe_dump(payload,sort_keys=False),encoding="utf-8")

def main():
    p=argparse.ArgumentParser(description="Step 37B: Compare baseline and demand-growth scenarios.")
    p.add_argument("--ltap",required=True)
    p.add_argument("--lane-graph",required=True)
    p.add_argument("--bin-map",required=True)
    p.add_argument("--output-dir",required=True)
    p.add_argument("--window-minutes",type=int,default=15)
    a=p.parse_args()
    out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True)
    defs=out/"definitions";defs.mkdir(parents=True,exist_ok=True)
    specs=[("Baseline",1.0),("Demand +10%",1.10),("Demand +20%",1.20),("Demand +40%",1.40)]
    rows=[]
    for name,mult in specs:
        stem=name.lower().replace(" ","_").replace("+","plus_").replace("%","pct")
        sf=defs/f"{stem}.yaml";write_scenario(sf,name,mult)
        scenario=load_scenario(sf)
        sd=out/stem;sd.mkdir(parents=True,exist_ok=True)
        summary,events,lane_total,lane_window=evaluate_demand_scenario(
            a.ltap,a.lane_graph,a.bin_map,scenario,a.window_minutes
        )
        events.to_csv(sd/"scenario_events.csv",index=False)
        lane_total.to_csv(sd/"scenario_lane_total.csv",index=False)
        lane_window.to_csv(sd/"scenario_lane_window.csv",index=False)
        (sd/"scenario_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
        rows.append(summary)
    comp=pd.DataFrame(rows)
    base=comp[comp["scenario_name"]=="Baseline"].iloc[0]
    comp["distance_delta_pct"]=(comp["total_distance_ft"]-base["total_distance_ft"])/base["total_distance_ft"]*100
    denom=max(float(base["peak_lane_traversals_per_window"]),1)
    comp["peak_lane_delta_pct"]=(comp["peak_lane_traversals_per_window"]-base["peak_lane_traversals_per_window"])/denom*100
    comp.to_csv(out/"demand_scenario_comparison.csv",index=False)
    (out/"demand_scenario_comparison.json").write_text(comp.to_json(orient="records",indent=2),encoding="utf-8")
    print(comp.to_json(orient="records",indent=2))

if __name__=="__main__":main()
