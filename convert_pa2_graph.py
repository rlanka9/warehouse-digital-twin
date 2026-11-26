from __future__ import annotations
import argparse,json
from pathlib import Path
from warehouse_des.physical.adapter import adapt_graph_dict
from warehouse_des.physical import WarehouseNetwork

def main():
    ap=argparse.ArgumentParser(description="Convert/validate an existing PA2 warehouse graph for Simulation Studio v0.6.1")
    ap.add_argument("input",help="Existing PA2 graph JSON, e.g. work\\PA2\\20260101_20260801\\graph\\baseline_graph.json")
    ap.add_argument("--output",default="config/networks/pa2_physical.json")
    ap.add_argument("--warehouse",default="PA2")
    args=ap.parse_args()
    src=Path(args.input); data=json.loads(src.read_text(encoding="utf-8"))
    out=adapt_graph_dict(data,args.warehouse)
    net=WarehouseNetwork.from_dict(out)
    dst=Path(args.output);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_text(json.dumps(out,indent=2),encoding="utf-8")
    kinds={}
    for n in net.nodes.values():kinds[n.kind]=kinds.get(n.kind,0)+1
    print(json.dumps({"input":str(src),"output":str(dst),"nodes":len(net.nodes),"edges":len(net.edges),"node_kinds":kinds},indent=2))
if __name__=="__main__":main()
