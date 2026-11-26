import argparse,json
from pathlib import Path
from padc_app.adapters.ltap import load_ltap
from padc_app.adapters.lagp import load_lagp
from padc_app.adapters.lqua import load_lqua
from padc_app.analytics.profile import profile_data
from padc_app.optimization.slotting import recommend_moves,move_overrides
from padc_app.replay.engine import ReplayEngine
from padc_app.settings import load_config
p=argparse.ArgumentParser(); p.add_argument("--ltap",required=True); p.add_argument("--lagp",required=True); p.add_argument("--lqua",required=True); p.add_argument("--max-events",type=int,default=10000); p.add_argument("--max-moves",type=int,default=25); p.add_argument("--output",default="output"); a=p.parse_args(); cfg=load_config(); e=load_ltap(a.ltap,a.max_events); b=load_lagp(a.lagp); q=load_lqua(a.lqua); eng=ReplayEngine(b,cfg); base=eng.replay(e); moves=recommend_moves(e,b,cfg,a.max_moves); scen=eng.replay(e,move_overrides(moves)); result={"profile":profile_data(e,b,q),"baseline":base.to_dict(),"scenario":scen.to_dict(),"moves":[m.to_dict() for m in moves],"improvement":{"distance_reduction_pct":round(100*(base.total_distance_ft-scen.total_distance_ft)/base.total_distance_ft,2) if base.total_distance_ft else 0,"work_time_reduction_pct":round(100*(base.total_work_seconds-scen.total_work_seconds)/base.total_work_seconds,2) if base.total_work_seconds else 0}}; out=Path(a.output); out.mkdir(exist_ok=True); (out/"padc_replay_result.json").write_text(json.dumps(result,indent=2)); print(json.dumps(result["improvement"],indent=2))
