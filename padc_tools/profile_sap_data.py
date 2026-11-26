import argparse,json
from padc_app.adapters.ltap import load_ltap
from padc_app.adapters.lagp import load_lagp
from padc_app.adapters.lqua import load_lqua
from padc_app.analytics.profile import profile_data
p=argparse.ArgumentParser(); p.add_argument("--ltap",required=True); p.add_argument("--lagp",required=True); p.add_argument("--lqua",required=True); p.add_argument("--max-rows",type=int); a=p.parse_args(); print(json.dumps(profile_data(load_ltap(a.ltap,a.max_rows),load_lagp(a.lagp,a.max_rows),load_lqua(a.lqua,a.max_rows)),indent=2))
