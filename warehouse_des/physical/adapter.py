from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .network import WarehouseNetwork


def _num(d: dict, *keys, default=0.0):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            try: return float(d[k])
            except (TypeError, ValueError): pass
    return float(default)


def _node_id(x: Any) -> str:
    if isinstance(x, str): return x
    if isinstance(x, (int, float)): return str(x)
    if isinstance(x, dict):
        for k in ("id", "node", "name", "key"):
            if k in x: return str(x[k])
    raise ValueError(f"Cannot determine graph node id from {x!r}")


def _kind(node_id: str, d: dict) -> str:
    explicit = d.get("kind") or d.get("type") or d.get("node_type")
    if explicit: return str(explicit).lower()
    u=node_id.upper()
    if u.startswith("BIN::"): return "bin"
    if u.startswith("AISLE::"): return "aisle"
    if u.startswith("ZONE::"): return "zone"
    if "SHIPPING" in u or "STAGE" in u: return "staging"
    if "INTERSECTION" in u or u.startswith("I::") or u.startswith("X::"): return "intersection"
    return "waypoint"


def adapt_graph_dict(data: dict, warehouse: str | None = None) -> dict:
    """Normalize common warehouse/NetworkX JSON graphs to Studio's physical schema."""
    if not isinstance(data, dict):
        raise ValueError("Graph JSON must be an object")
    raw_nodes = data.get("nodes") or data.get("vertices") or []
    raw_edges = data.get("edges") or data.get("links") or data.get("arcs") or []
    # NetworkX adjacency_data: nodes[] plus adjacency[] aligned by node index.
    if not raw_edges and data.get("adjacency") and raw_nodes:
        raw_edges=[]; seen=set()
        node_ids=[_node_id(x) for x in raw_nodes]
        for i,neighbors in enumerate(data.get("adjacency",[])):
            if i>=len(node_ids): break
            a=node_ids[i]
            for nb in neighbors:
                b=_node_id(nb)
                key=tuple(sorted((a,b)))
                if key in seen: continue
                seen.add(key)
                d=dict(nb) if isinstance(nb,dict) else {}
                d.update({"source":a,"target":b})
                raw_edges.append(d)
    if not raw_nodes or not raw_edges:
        raise ValueError("Graph requires non-empty nodes and edges/links/adjacency")

    nodes=[]
    for raw in raw_nodes:
        d = dict(raw) if isinstance(raw, dict) else {"id": raw}
        nid=_node_id(d)
        nested_meta=d.get("metadata") if isinstance(d.get("metadata"),dict) else {}
        meta={k:v for k,v in d.items() if k not in {"id","node","name","key","kind","type","node_type","x","y","z","zone","capacity","metadata"}}
        meta={**nested_meta,**meta}
        nodes.append({
            "id": nid,
            "kind": _kind(nid,d),
            "capacity": int(d.get("capacity", 1 if _kind(nid,d)=="intersection" else 999)),
            "x": _num(d,"x","X","coord_x",default=0),
            "y": _num(d,"y","Y","coord_y",default=0),
            "zone": d.get("zone") or d.get("ZONE"),
            "metadata": {**meta, **({"z": _num(d,"z","Z",default=0)} if any(k in d for k in ("z","Z")) else {})}
        })

    edges=[]
    for i,raw in enumerate(raw_edges,1):
        if isinstance(raw,dict):
            d=dict(raw)
        elif isinstance(raw,(list,tuple)) and len(raw)>=2:
            d={"source":raw[0],"target":raw[1]}
            if len(raw)>=3:
                if isinstance(raw[2],dict): d.update(raw[2])
                else: d["distance_ft"]=raw[2]
        else:
            raise ValueError(f"Unsupported edge representation at index {i}: {raw!r}")
        a=d.get("a",d.get("source",d.get("from",d.get("u"))))
        b=d.get("b",d.get("target",d.get("to",d.get("v"))))
        if a is None or b is None: raise ValueError(f"Edge {i} is missing endpoints")
        eid=str(d.get("id") or d.get("key") or f"E{i:06d}")
        dist=_num(d,"distance_ft","distance","length_ft","length","weight","cost",default=1)
        allowed=d.get("allowed_modes",("picker","forklift","agv"))
        if isinstance(allowed,str): allowed=[x.strip() for x in allowed.split(",") if x.strip()]
        directed=bool(d.get("directed",False))
        edges.append({
            "id":eid,"a":str(a),"b":str(b),"distance_ft":max(0.001,dist),
            "bidirectional":bool(d.get("bidirectional",not directed)),
            "occupancy":dict(d.get("occupancy") or {}),
            "width_ft": d.get("width_ft"), "aisle_approach": d.get("aisle_approach"),
            "physical_aisle_id": d.get("physical_aisle_id"),
            "control_group": d.get("control_group"),
            "control_capacity": max(1, int(d.get("control_capacity") or 1)),
            "control_clearance_s": max(0.0, _num(d, "control_clearance_s")),
            "capacity":max(1,int(d.get("capacity",2))),
            "speed_limit_ft_s": d.get("speed_limit_ft_s"),
            "allowed_modes":list(allowed)
        })
    return {"nodes":nodes,"edges":edges,"metadata":{"warehouse":warehouse,"adapter":"auto"}}


def load_network(source: str | Path | dict, warehouse: str | None = None) -> WarehouseNetwork:
    data=source
    if isinstance(source,(str,Path)):
        p=Path(source)
        if not p.exists(): raise FileNotFoundError(f"Physical graph not found: {p}")
        if p.suffix.lower() in {".graphml", ".xml"}:
            try:
                import networkx as nx
            except ImportError as exc:
                raise ImportError("GraphML loading requires networkx. Install with: pip install networkx") from exc
            g=nx.read_graphml(p)
            data=nx.node_link_data(g)
        else:
            data=json.loads(p.read_text(encoding="utf-8"))
    # Canonical and legacy formats go through normalization so aliases/kinds are consistent.
    return WarehouseNetwork.from_dict(adapt_graph_dict(data,warehouse=warehouse))
