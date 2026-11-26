from pathlib import Path
import argparse,json,sys
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

from padc_app.simulation.scenario_engine import ScenarioDefinition
from padc_app.simulation.integrated_what_if_engine import evaluate_integrated_scenario,score_comparison


def main():
    p=argparse.ArgumentParser(description="Step 38: Demand + slotting + congestion what-if optimizer.")
    p.add_argument("--ltap",required=True)
    p.add_argument("--lane-graph",required=True)
    p.add_argument("--bin-map",required=True)
    p.add_argument("--slotting-dir",required=True)
    p.add_argument("--output-dir",required=True)
    p.add_argument("--demand-multiplier",type=float,default=1.20)
    p.add_argument("--window-minutes",type=int,default=15)
    p.add_argument("--travel-weight",type=float,default=0.55)
    p.add_argument("--congestion-weight",type=float,default=0.35)
    p.add_argument("--move-weight",type=float,default=0.10)
    a=p.parse_args()

    out=Path(a.output_dir)
    out.mkdir(parents=True,exist_ok=True)
    slotdir=Path(a.slotting_dir)

    specs=[
        ("Baseline",1.00,None),
        (f"Demand +{int(round((a.demand_multiplier-1)*100))}%",a.demand_multiplier,None),
        ("Top 10 Slotting",1.00,slotdir/"scenario_top_10.csv"),
        (f"Top 10 +{int(round((a.demand_multiplier-1)*100))}%",a.demand_multiplier,slotdir/"scenario_top_10.csv"),
        ("Top 25 Slotting",1.00,slotdir/"scenario_top_25.csv"),
        (f"Top 25 +{int(round((a.demand_multiplier-1)*100))}%",a.demand_multiplier,slotdir/"scenario_top_25.csv"),
        ("Top 50 Slotting",1.00,slotdir/"scenario_top_50.csv"),
        (f"Top 50 +{int(round((a.demand_multiplier-1)*100))}%",a.demand_multiplier,slotdir/"scenario_top_50.csv"),
    ]

    rows=[]
    for name,mult,moves in specs:
        if moves is not None and not moves.exists():
            continue
        scenario=ScenarioDefinition(
            name=name,
            description="Integrated PA2 what-if scenario",
            demand_volume_multiplier=mult,
            demand_sampling_mode="bootstrap",
            random_seed=42,
            physical_model_status="ASSUMED_PRE_VISIT",
            pack_station_count=5,
        )
        summary,events,lane_total,lane_window=evaluate_integrated_scenario(
            a.ltap,a.lane_graph,a.bin_map,scenario,moves,a.window_minutes
        )
        stem=(name.lower().replace(" ","_").replace("+","plus_").replace("%","pct"))
        sd=out/stem
        sd.mkdir(parents=True,exist_ok=True)
        events.to_csv(sd/"scenario_events.csv",index=False)
        lane_total.to_csv(sd/"scenario_lane_total.csv",index=False)
        lane_window.to_csv(sd/"scenario_lane_window.csv",index=False)
        (sd/"scenario_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
        rows.append(summary)

    comp=pd.DataFrame(rows)
    scored=score_comparison(
        comp,
        travel_weight=a.travel_weight,
        congestion_weight=a.congestion_weight,
        move_weight=a.move_weight,
    )
    scored=scored.sort_values("scenario_score",ascending=False).reset_index(drop=True)
    scored.insert(0,"rank",range(1,len(scored)+1))

    scored.to_csv(out/"integrated_scenario_comparison.csv",index=False)
    (out/"integrated_scenario_comparison.json").write_text(
        scored.to_json(orient="records",indent=2),encoding="utf-8"
    )

    best=scored.iloc[0].to_dict()
    summary={
        "demand_multiplier":a.demand_multiplier,
        "weights":{
            "travel":a.travel_weight,
            "congestion":a.congestion_weight,
            "moves":a.move_weight,
        },
        "scenarios_evaluated":len(scored),
        "best_scenario":best,
        "note":"Score is pre-calibration decision support. Physical routes and lane capacity remain assumptions until warehouse validation."
    }
    (out/"integrated_optimizer_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
