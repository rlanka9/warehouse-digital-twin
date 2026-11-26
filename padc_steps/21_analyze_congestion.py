from __future__ import annotations
from pathlib import Path
import argparse,json,sys
import networkx as nx
PROJECT_ROOT=Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0,str(PROJECT_ROOT))
from padc_app.adapters.ltap import load_ltap
from padc_app.analytics.congestion_analyzer import CongestionAnalyzer, export_congestion

def main():
    p=argparse.ArgumentParser(description="Stage 21: Congestion analysis")
    p.add_argument("--ltap",required=True); p.add_argument("--graph",required=True); p.add_argument("--warehouse",default="PA2"); p.add_argument("--output-dir",required=True); a=p.parse_args()
    edge,aisle,hourly,s=CongestionAnalyzer(nx.read_graphml(a.graph),a.warehouse).analyze(load_ltap(a.ltap)); paths=export_congestion(edge,aisle,hourly,s,a.output_dir)
    print(json.dumps({"summary":s,"outputs":{k:str(v) for k,v in paths.items()}},indent=2))
if __name__=="__main__": main()
