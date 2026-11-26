from __future__ import annotations
from pathlib import Path
import argparse, json, sys
PROJECT_ROOT=Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0,str(PROJECT_ROOT))
from padc_app.visualization.openusd_bridge import export_bin_layer, export_graph_layer, export_scenario_layer, export_root_stage, write_manifest

def main():
    p=argparse.ArgumentParser(description="Stage 26: merge PA2 simulation with OpenUSD/Omniverse")
    p.add_argument("--parsed-bins",required=True); p.add_argument("--graph",required=True); p.add_argument("--scenario-result"); p.add_argument("--layout-usd"); p.add_argument("--output-dir",required=True)
    a=p.parse_args(); out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True)
    bins=export_bin_layer(a.parsed_bins,out/"PA2_SAP_Bins.usda")
    graph=export_graph_layer(a.graph,out/"PA2_Warehouse_Graph.usda")
    scenario=export_scenario_layer(a.scenario_result,out/"PA2_Scenario.usda") if a.scenario_result else None
    root=export_root_stage(out/"PA2_DigitalTwin.usda",layout_usd=a.layout_usd,bins_usd=bins,graph_usd=graph,scenario_usd=scenario)
    manifest=write_manifest(out/"PA2_DigitalTwin_manifest.json",root_stage=root,physical_layout=a.layout_usd,sap_bins=bins,warehouse_graph=graph,scenario=scenario)
    print(json.dumps({"status":"COMPLETED","root_stage":str(root),"manifest":str(manifest),"layers":{"physical_layout":a.layout_usd,"sap_bins":str(bins),"warehouse_graph":str(graph),"scenario":str(scenario) if scenario else None}},indent=2))
if __name__=="__main__": main()
