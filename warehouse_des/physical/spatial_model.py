from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import json, math


def load_spatial_model(source):
    if isinstance(source, dict):
        return source
    return json.loads(Path(source).read_text(encoding="utf-8"))


class CalibratedWarehouseGeometry:
    """Warehouse spatial model calibrated from a floor-plan reference.

    SAP/WMS metadata supplies operational identity (zone/aisle/bay); the
    spatial model supplies physical placement.  Distances in the DES remain
    governed by WarehouseNetwork unless explicitly replaced elsewhere.
    """
    def __init__(self, network, spatial_model):
        self.net = network
        self.model = load_spatial_model(spatial_model)
        self.node_positions = {}
        self.node_to_aisle = {}
        self.aisles = {}
        self._build()

    @staticmethod
    def _meta(node, *keys, default=""):
        md=node.metadata or {}
        for k in keys:
            v=md.get(k)
            if v not in (None, ""):
                return str(v).strip()
        return default

    @staticmethod
    def _num(v):
        try: return float(v)
        except Exception: return None

    def _build(self):
        grouped=defaultdict(list)
        for nid,node in self.net.nodes.items():
            if not (node.kind=="bin" or str(nid).upper().startswith("BIN::")):
                continue
            zone=(self._meta(node,"zone",default=node.zone or "") or "").upper()
            aisle=self._meta(node,"aisle","aisle_id")
            bay=self._meta(node,"bay")
            if not aisle:
                b=self._meta(node,"storage_bin","bin")
                if b and len(b)>=3 and b[0].isalpha() and b[1:3].isdigit():
                    zone=zone or b[0].upper(); aisle=str(int(b[1:3]))
            if zone in self.model.get("blocks",{}) and aisle:
                grouped[(zone,str(aisle))].append((nid,self._num(bay),node))

        by_zone=defaultdict(list)
        for zone,aisle in grouped:
            by_zone[zone].append(aisle)
        for zone, vals in by_zone.items():
            def sk(a):
                try:return (0,float(a))
                except:return (1,str(a))
            vals=sorted(set(vals), key=sk)
            block=self.model["blocks"][zone]
            pad=12.0
            n=max(1,len(vals))
            for i,aisle in enumerate(vals):
                x=block["x"]+pad+(block["width"]-2*pad)*(i+.5)/n
                y1=block["y"]+8; y2=block["y"]+block["height"]-8
                self.aisles[(zone,aisle)]={"id":f"AISLE::{zone}::{aisle}","zone":zone,"aisle":aisle,"x1":x,"y1":y1,"x2":x,"y2":y2,"orientation":"vertical"}
                rows=grouped[(zone,aisle)]
                bays=[r[1] for r in rows if r[1] is not None]
                lo=min(bays) if bays else 0; hi=max(bays) if bays else 1
                span=max(1.0,hi-lo)
                for nid,bay,node in rows:
                    frac=.5 if bay is None else max(0,min(1,(bay-lo)/span))
                    y=y1+frac*(y2-y1)
                    self.node_positions[nid]=(x,y)
                    self.node_to_aisle[nid]=(zone,aisle)

        # explicit logical anchors override arbitrary graph coordinates
        for logical, xy in self.model.get("anchors",{}).items():
            for key in [logical, getattr(self.net,"logical_anchors",{}).get(logical)]:
                if key:
                    self.node_positions[str(key)]=(float(xy["x"]),float(xy["y"]))

    def _resolve(self, location):
        s=str(location)
        if s.upper() in self.model.get("anchors",{}):
            xy=self.model["anchors"][s.upper()]
            return s.upper(),(float(xy["x"]),float(xy["y"]))
        try:
            nid=self.net.resolve_location(location,strict=True)
        except Exception:
            return None,None
        if nid in self.node_positions:
            return nid,self.node_positions[nid]
        n=self.net.nodes[nid]
        return nid,(float(n.x),float(n.y))

    def _aisle_access(self,nid,p):
        a=self.aisles.get(self.node_to_aisle.get(nid))
        if not a:return p
        return (a["x1"],max(a["y1"],min(a["y2"],p[1])))

    @staticmethod
    def _dedupe(points):
        out=[]
        for p in points:
            if p is None:continue
            q=(float(p[0]),float(p[1]))
            if not out or math.hypot(q[0]-out[-1][0],q[1]-out[-1][1])>1e-6:out.append(q)
        return out

    def route_points(self,start,end):
        sn,sp=self._resolve(start); en,ep=self._resolve(end)
        if sp is None or ep is None:return []
        sa=self.aisles.get(self.node_to_aisle.get(sn)); ea=self.aisles.get(self.node_to_aisle.get(en))
        sap=self._aisle_access(sn,sp); eap=self._aisle_access(en,ep)
        if sa and ea and sa["id"]==ea["id"]:
            return self._dedupe([sp,sap,eap,ep])
        # Calibrated schematic uses major horizontal cross aisles. Choose the
        # nearer of the two principal cross-aisle elevations.
        cross=[c for c in self.model.get("cross_aisles",[]) if abs(c["y1"]-c["y2"])<1e-6]
        if sa and ea and cross:
            y=min([c["y1"] for c in cross], key=lambda cy:abs(cy-sap[1])+abs(cy-eap[1]))
            return self._dedupe([sp,sap,(sap[0],y),(eap[0],y),eap,ep])
        if sa:
            y=min([c["y1"] for c in cross], key=lambda cy:abs(cy-sap[1])+abs(cy-ep[1])) if cross else sap[1]
            return self._dedupe([sp,sap,(sap[0],y),(ep[0],y),ep])
        if ea:
            y=min([c["y1"] for c in cross], key=lambda cy:abs(cy-sp[1])+abs(cy-eap[1])) if cross else eap[1]
            return self._dedupe([sp,(sp[0],y),(eap[0],y),eap,ep])
        return self._dedupe([sp,ep])

    def tour_points(self,locations):
        out=[]
        for a,b in zip(locations,locations[1:]):
            leg=self.route_points(a,b)
            if out and leg and out[-1]==leg[0]:leg=leg[1:]
            out.extend(leg)
        return out

    def layout(self):
        zones=[]; racks=[]; aisles=[]
        for z,b in self.model.get("blocks",{}).items():
            zones.append({"zone":z,"min_x":b["x"],"max_x":b["x"]+b["width"],"min_y":b["y"],"max_y":b["y"]+b["height"],"aisle_count":sum(1 for k in self.aisles if k[0]==z),"calibrated":True})
        for a in self.aisles.values():
            aisles.append(dict(a,bin_count=sum(1 for k in self.node_to_aisle.values() if k==(a["zone"],a["aisle"]))))
            racks.append({"id":a["id"]+"::L","zone":a["zone"],"aisle":a["aisle"],"side":"L",**{k:a[k] for k in ("x1","y1","x2","y2","orientation")}})
            racks.append({"id":a["id"]+"::R","zone":a["zone"],"aisle":a["aisle"],"side":"R",**{k:a[k] for k in ("x1","y1","x2","y2","orientation")}})
        cross=[{"id":c["id"],"zone":"","points":[{"x":c["x1"],"y":c["y1"]},{"x":c["x2"],"y":c["y2"]}],"derived":False} for c in self.model.get("cross_aisles",[])]
        service=[]
        for s in self.model.get("service_areas",[]):
            service.append({"name":s["label"],"kind":s["kind"],"node_id":s["id"],"x":s["x"]+s["width"]/2,"y":s["y"]+s["height"]/2,"width":s["width"],"height":s["height"]})
        anchors=[{"name":k,"node_id":getattr(self.net,"logical_anchors",{}).get(k,k),"x":v["x"],"y":v["y"],"kind":"logical_anchor"} for k,v in self.model.get("anchors",{}).items()]
        c=self.model.get("canvas",{})
        return {"mode":"calibrated_spatial_model","fidelity":self.model.get("fidelity","CALIBRATED_SCHEMATIC"),"source_note":self.model.get("source_note"),"loaded":True,
                "aisles":aisles,"zones":zones,"rack_blocks":racks,"cross_aisles":cross,"anchors":anchors,"service_areas":service,
                "bounds":{"min_x":0,"max_x":float(c.get("width",920)),"min_y":0,"max_y":float(c.get("height",690))},
                "counts":{"aisles":len(aisles),"zones":len(zones),"rack_blocks":len(racks),"cross_aisles":len(cross),"service_areas":len(service)}}
