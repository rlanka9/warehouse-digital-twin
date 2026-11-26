from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import pandas as pd

ZONE_COLORS = {
    "E": (0.95, 0.48, 0.12), "W": (0.15, 0.45, 0.95),
    "P": (0.20, 0.70, 0.35), "R": (0.55, 0.30, 0.80),
    "C": (0.20, 0.75, 0.70), "L": (0.75, 0.55, 0.20),
    "H": (0.75, 0.35, 0.35), "?": (0.55, 0.55, 0.55),
}

def _safe_name(value: str) -> str:
    value = str(value or "UNKNOWN")
    name = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in value).strip("_") or "UNKNOWN"
    return "_" + name if name[0].isdigit() else name

def _vec3(values):
    return ", ".join(f"({float(x):.3f}, {float(y):.3f}, {float(z):.3f})" for x, y, z in values)

def _colors(values):
    return ", ".join(f"({float(r):.4f}, {float(g):.4f}, {float(b):.4f})" for r, g, b in values)

def _strings(values):
    return ", ".join(json.dumps(str(v)) for v in values)

def export_bin_layer(parsed_bins_csv, output_path, point_width_ft=1.2):
    frame = pd.read_csv(parsed_bins_csv, dtype={"warehouse": str, "storage_type": str, "storage_bin": str, "zone": str})
    points = list(zip(pd.to_numeric(frame["x"], errors="coerce").fillna(0), pd.to_numeric(frame["y"], errors="coerce").fillna(0), pd.to_numeric(frame["z"], errors="coerce").fillna(0)))
    colors = [ZONE_COLORS.get(str(z), ZONE_COLORS["?"]) for z in frame["zone"].fillna("?")]
    widths = [point_width_ft] * len(frame)
    text = f'''#usda 1.0
(
    defaultPrim = "SAPBins"
    metersPerUnit = 0.3048
    upAxis = "Z"
)

def Xform "SAPBins"
{{
    custom string sourceSystem = "SAP WM"
    custom string sourceTable = "LAGP"
    def Points "Locations"
    {{
        point3f[] points = [{_vec3(points)}]
        float[] widths = [{", ".join(f"{w:.3f}" for w in widths)}]
        color3f[] primvars:displayColor = [{_colors(colors)}] (interpolation = "vertex")
        string[] primvars:storageType = [{_strings(frame["storage_type"])}] (interpolation = "vertex")
        string[] primvars:storageBin = [{_strings(frame["storage_bin"])}] (interpolation = "vertex")
        string[] primvars:zone = [{_strings(frame["zone"].fillna("?"))}] (interpolation = "vertex")
    }}
}}
'''
    output = Path(output_path); output.parent.mkdir(parents=True, exist_ok=True); output.write_text(text, encoding="utf-8"); return output

def _node_position(graph, node):
    a = graph.nodes[node]; return (float(a.get("x",0)), float(a.get("y",0)), float(a.get("z",0)))

def export_graph_layer(graph_path, output_path):
    graph = nx.read_graphml(graph_path)
    curve_points=[]; curve_counts=[]; edge_types=[]
    for left,right,attrs in graph.edges(data=True):
        if not bool(attrs.get("walkable", True)): continue
        curve_points.extend([_node_position(graph,left), _node_position(graph,right)])
        curve_counts.append(2); edge_types.append(str(attrs.get("edge_type","")))
    text = f'''#usda 1.0
(
    defaultPrim = "WarehouseGraph"
    metersPerUnit = 0.3048
    upAxis = "Z"
)

def Xform "WarehouseGraph"
{{
    def BasisCurves "WalkableEdges"
    {{
        uniform token type = "linear"
        uniform token wrap = "nonperiodic"
        int[] curveVertexCounts = [{", ".join(map(str, curve_counts))}]
        point3f[] points = [{_vec3(curve_points)}]
        float[] widths = [{", ".join(["0.35"] * len(curve_counts))}] (interpolation = "uniform")
        color3f[] primvars:displayColor = [{", ".join(["(0.85, 0.78, 0.20)"] * len(curve_counts))}] (interpolation = "uniform")
        string[] primvars:edgeType = [{_strings(edge_types)}] (interpolation = "uniform")
    }}
}}
'''
    output=Path(output_path); output.parent.mkdir(parents=True,exist_ok=True); output.write_text(text,encoding="utf-8"); return output

def export_scenario_layer(scenario_result_json, output_path):
    payload=json.loads(Path(scenario_result_json).read_text(encoding="utf-8")); meta=payload.get("scenario",{}); execution=payload.get("execution",{}); kpis=payload.get("kpis",{})
    attrs=[]
    for key,value in sorted(kpis.items()):
        if isinstance(value,(int,float)) and not isinstance(value,bool): attrs.append(f'    custom double kpi:{_safe_name(key)} = {float(value):.6f}')
    text=f'''#usda 1.0
(
    defaultPrim = "Scenario"
    metersPerUnit = 0.3048
    upAxis = "Z"
)

def Xform "Scenario"
{{
    custom string scenarioId = {json.dumps(str(meta.get("id","SCENARIO")))}
    custom string scenarioName = {json.dumps(str(meta.get("name",meta.get("id","SCENARIO"))))}
    custom string executionStatus = {json.dumps(str(execution.get("status","UNKNOWN")))}
{chr(10).join(attrs)}
}}
'''
    output=Path(output_path); output.parent.mkdir(parents=True,exist_ok=True); output.write_text(text,encoding="utf-8"); return output

def export_root_stage(output_path, layout_usd=None, bins_usd=None, graph_usd=None, scenario_usd=None):
    output=Path(output_path); output.parent.mkdir(parents=True,exist_ok=True); layers=[]
    for candidate in (layout_usd,bins_usd,graph_usd,scenario_usd):
        if candidate:
            p=Path(candidate)
            try: ref=p.resolve().relative_to(output.parent.resolve())
            except ValueError: ref=p.resolve()
            layers.append(str(ref).replace('\\','/'))
    layer_lines='\n'.join(f'        @{layer}@,' for layer in layers)
    text=f'''#usda 1.0
(
    defaultPrim = "PA2_DigitalTwin"
    metersPerUnit = 0.3048
    upAxis = "Z"
    subLayers = [
{layer_lines}
    ]
)

def Xform "PA2_DigitalTwin"
{{
    custom string architecture = "SAP WM + Simulation Engine + OpenUSD/Omniverse"
}}
'''
    output.write_text(text,encoding="utf-8"); return output

def write_manifest(output_path, **kwargs):
    payload={"digital_twin":"PA2","ownership":{"simulation_truth":"Python PA2 simulation engine","business_data":"SAP WM","spatial_exchange":"OpenUSD","visualization":"NVIDIA Omniverse"},"layers":{k:str(v) if v else None for k,v in kwargs.items()},"calibration_note":"Physical geometry remains provisional until warehouse visit."}
    output=Path(output_path); output.write_text(json.dumps(payload,indent=2),encoding="utf-8"); return output
