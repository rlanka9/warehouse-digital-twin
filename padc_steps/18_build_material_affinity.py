from __future__ import annotations
from pathlib import Path
import argparse,json,sys
PROJECT_ROOT=Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0,str(PROJECT_ROOT))
from padc_app.adapters.ltap import load_ltap
from padc_app.analytics.material_affinity import build_material_affinity, export_affinity

def main():
    p=argparse.ArgumentParser(description="Stage 18: Material affinity")
    p.add_argument("--ltap",required=True); p.add_argument("--group-mode",choices=["transfer_order","picker_window"],default="transfer_order")
    p.add_argument("--window-minutes",type=int,default=30); p.add_argument("--minimum-pair-count",type=int,default=2); p.add_argument("--output-dir",required=True)
    a=p.parse_args(); df,s=build_material_affinity(load_ltap(a.ltap),a.group_mode,a.window_minutes,a.minimum_pair_count)
    paths=export_affinity(df,s,a.output_dir); print(json.dumps({"summary":s,"outputs":{k:str(v) for k,v in paths.items()}},indent=2))
if __name__=="__main__": main()
