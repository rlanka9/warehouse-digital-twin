from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import networkx as nx

from .model import Order

PICK_SOURCE_TYPES = {"200","210","400","410","500","510","520","915"}
OUTBOUND_MOVEMENTS = {"601"}


def _s(v): return "" if v is None else str(v).strip()

def _first(row, names):
    upper={str(k).upper():v for k,v in row.items()}
    for n in names:
        v=_s(upper.get(n.upper()))
        if v: return v
    return ""

def _sap_date(v):
    raw=_s(v).replace("-","").replace("/","")
    if not raw:
        return None
    candidate=raw[:8]
    # SAP commonly uses 00000000 for an unset DATS value. Treat all-zero
    # and malformed calendar values as missing instead of failing the load.
    if len(candidate)!=8 or not candidate.isdigit() or candidate=="00000000":
        return None
    try:
        return datetime.strptime(candidate, "%Y%m%d").date()
    except ValueError:
        return None

def _sap_time(v):
    raw=_s(v).replace(":","").split(".")[0]
    if not raw:
        return None
    candidate=raw.zfill(6)[:6]
    if len(candidate)!=6 or not candidate.isdigit():
        return None
    try:
        return datetime.strptime(candidate, "%H%M%S").time()
    except ValueError:
        return None

def _timestamp_with_source(row, *, purpose="release"):
    """Resolve an SAP timestamp and report which field pair supplied it.

    For DES arrivals, TO creation/release is preferred over confirmation.
    Confirmation (QDATU/QZEIT) is deliberately last because it represents an
    observed downstream event, not the time work became available.
    """
    if purpose == "release":
        pairs=[("BDATU","BZEIT"),("ADATU","AZEIT"),("ERDAT","ERZET"),("QDATU","QZEIT")]
    else:
        pairs=[("QDATU","QZEIT"),("BDATU","BZEIT"),("ADATU","AZEIT"),("ERDAT","ERZET")]

    first_date_only=None
    for d,t in pairs:
        dv=_first(row,[d]); tv=_first(row,[t])
        date=_sap_date(dv); time=_sap_time(tv)
        if date and time:
            return datetime.combine(date,time), f"{d}/{t}"
        if date and first_date_only is None:
            first_date_only=(datetime.combine(date,datetime.min.time()), f"{d}/DATE_ONLY")
    return first_date_only if first_date_only else (None, "MISSING")

def _timestamp(row):
    return _timestamp_with_source(row, purpose="release")[0]

@dataclass
class PA2LoadReport:
    ltap_rows: int=0
    joined_rows: int=0
    outbound_rows: int=0
    routed_rows: int=0
    unrouted_rows: int=0
    orders: int=0
    timestamp_resolution: str="unknown"
    timestamp_source_counts: dict | None=None
    missing_timestamp_events: int=0
    missing_timestamp_orders: int=0
    release_span_days: float=0.0

class WarehouseGraphRouter:
    """Exact graph routing with cached bin-to-shipping distances."""
    def __init__(self, graph_path: Path, warehouse: str="PA2"):
        self.graph=nx.read_graphml(graph_path)
        self.warehouse=warehouse
        self.shipping=f"SHIPPING::{warehouse}"
        if self.shipping not in self.graph:
            # Newer PA2 lane model may use PACK::PA2.
            alt=f"PACK::{warehouse}"
            if alt in self.graph: self.shipping=alt
            else: raise KeyError(f"No SHIPPING::{warehouse} or PACK::{warehouse} anchor in graph")
        self.weight="distance_ft" if any("distance_ft" in d for *_,d in self.graph.edges(data=True)) else "weight"

    def node(self, storage_type:str, storage_bin:str):
        exact=f"BIN::{self.warehouse}::{storage_type}::{storage_bin}"
        if exact in self.graph: return exact
        # Support lane-network graphs whose bin IDs differ.
        for n,d in self.graph.nodes(data=True):
            if _s(d.get("storage_bin")).upper()==storage_bin.upper() and (not storage_type or _s(d.get("storage_type"))==storage_type):
                return n
        return None

    @lru_cache(maxsize=100000)
    def distance_to_shipping(self, storage_type:str, storage_bin:str):
        n=self.node(storage_type,storage_bin)
        if not n: return None
        try: return float(nx.shortest_path_length(self.graph,n,self.shipping,weight=self.weight))
        except (nx.NetworkXNoPath,nx.NodeNotFound): return None


def load_pa2_orders(ltak_path:Path, ltap_path:Path, graph_path:Path, warehouse="PA2", movement_types=None, source_types=None):
    movement_types=set(movement_types or OUTBOUND_MOVEMENTS)
    source_types=set(source_types or PICK_SOURCE_TYPES)
    with ltak_path.open(newline="",encoding="utf-8-sig") as f:
        headers=list(csv.DictReader(f))
    hdr={(_first(r,["LGNUM"]),_first(r,["TANUM"])):r for r in headers}
    router=WarehouseGraphRouter(graph_path,warehouse)
    report=PA2LoadReport()
    events=[]
    with ltap_path.open(newline="",encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            report.ltap_rows+=1
            key=(_first(r,["LGNUM"]),_first(r,["TANUM"]))
            h=hdr.get(key,{})
            if h: report.joined_rows+=1
            bwlvs=_first(r,["BWLVS"]) or _first(h,["BWLVS"])
            src_type=_first(r,["VLTYP"])
            src_bin=_first(r,["VLPLA"])
            if movement_types and bwlvs not in movement_types: continue
            if source_types and src_type not in source_types: continue
            report.outbound_rows+=1
            dist=router.distance_to_shipping(src_type,src_bin)
            if dist is None:
                report.unrouted_rows+=1; continue
            report.routed_rows+=1
            # Resolve line first, then header. This prevents LTAP placeholders
            # such as 00000000 from masking a valid LTAK timestamp.
            ts, ts_source = _timestamp_with_source(r, purpose="release")
            if ts is None:
                ts, ts_source = _timestamp_with_source(h, purpose="release")
                if ts is not None:
                    ts_source = "LTAK:" + ts_source
            else:
                ts_source = "LTAP:" + ts_source
            events.append({
                "tanum":key[1], "tapos":_first(r,["TAPOS"]), "material":_first(r,["MATNR"]),
                "source_type":src_type,"source_bin":src_bin,"distance":dist,"ts":ts,"ts_source":ts_source
            })
    if not events: return [],report
    timestamps=[e["ts"] for e in events if e["ts"]]
    origin=min(timestamps) if timestamps else None
    source_counts=defaultdict(int)
    for e in events:
        source_counts[e.get("ts_source","MISSING")]+=1
    report.timestamp_source_counts=dict(sorted(source_counts.items()))
    report.missing_timestamp_events=sum(1 for e in events if not e["ts"])
    report.timestamp_resolution="SAP release/creation timestamp" if origin and len({t.time() for t in timestamps})>1 else "date-only / coarse"
    if timestamps:
        report.release_span_days=round((max(timestamps)-min(timestamps)).total_seconds()/86400.0,3)
    grouped=defaultdict(list)
    for e in events: grouped[e["tanum"]].append(e)
    orders=[]
    for tanum,lines in grouped.items():
        valid_ts=[x["ts"] for x in lines if x["ts"]]
        if not valid_ts:
            report.missing_timestamp_orders+=1
        release=((min(valid_ts)-origin).total_seconds()/60.0) if origin and valid_ts else 0.0
        # v0.2 models a TO as one picker job. Approximate route burden as sum of bin->shipping legs;
        # v0.3 will replace this with multi-stop picker-tour routing.
        distance=sum(x["distance"] for x in lines)
        first=lines[0]
        orders.append(Order(order_id=f"TO-{tanum}",release_minute=max(0,release),source_zone=first["source_bin"][:1] or "?",distance_to_pick_ft=0.0,distance_to_stage_ft=distance,pick_lines=len(lines)))
    report.orders=len(orders)
    return sorted(orders,key=lambda x:(x.release_minute,x.order_id)),report
