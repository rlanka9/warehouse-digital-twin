from __future__ import annotations
from pathlib import Path
import argparse, json, sys
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0, str(PROJECT_ROOT))
from padc_app.adapters.ltap import load_ltap
from padc_app.analytics.demand_classification import classify_materials, export_classification

def main():
    p=argparse.ArgumentParser(description="Stage 17: ABC/XYZ classification")
    p.add_argument("--ltap", required=True); p.add_argument("--output-dir", required=True)
    p.add_argument("--abc-a", type=float, default=.80); p.add_argument("--abc-b", type=float, default=.95)
    p.add_argument("--xyz-x-cv", type=float, default=.50); p.add_argument("--xyz-y-cv", type=float, default=1.0)
    a=p.parse_args()
    result=classify_materials(load_ltap(a.ltap), a.abc_a, a.abc_b, a.xyz_x_cv, a.xyz_y_cv)
    paths=export_classification(result,a.output_dir)
    print(json.dumps({"summary":result.summary,"outputs":{k:str(v) for k,v in paths.items()}},indent=2))
if __name__=="__main__": main()
