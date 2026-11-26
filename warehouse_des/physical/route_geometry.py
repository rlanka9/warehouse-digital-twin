from __future__ import annotations
from dataclasses import dataclass
from collections import defaultdict
from statistics import median
import math


@dataclass
class AisleGeometry:
    id: str
    zone: str
    aisle: str
    x1: float
    y1: float
    x2: float
    y2: float
    orientation: str
    bin_count: int

    @property
    def endpoints(self):
        return [(self.x1, self.y1), (self.x2, self.y2)]


class DerivedWarehouseGeometry:
    """Derive a walkable visual topology from WMS bin metadata/coordinates.

    The existing WarehouseNetwork remains the DES/routing authority.  This
    object adds aisle-centerline geometry so a route is displayed as a picker
    walking along aisles/cross-aisles instead of jumping through abstract
    ZONE/AISLE graph nodes.
    """

    def __init__(self, network):
        self.net = network
        self.aisles: dict[tuple[str, str], AisleGeometry] = {}
        self.node_to_aisle: dict[str, tuple[str, str]] = {}
        self._layout_cache = None
        self._build()

    @staticmethod
    def _meta(node, *keys, default=""):
        md = node.metadata or {}
        for k in keys:
            v = md.get(k)
            if v not in (None, ""):
                return str(v).strip()
        return default

    def _build(self):
        groups = defaultdict(list)
        for nid, node in self.net.nodes.items():
            is_bin = node.kind == "bin" or str(nid).upper().startswith("BIN::")
            if not is_bin:
                continue
            zone = self._meta(node, "zone", default=node.zone or "")
            aisle = self._meta(node, "aisle", "aisle_id")
            if not aisle:
                # PA2 canonical ids usually have an aisle attribute; if absent,
                # use a conservative bin-name parser only for display grouping.
                b = self._meta(node, "storage_bin", "bin")
                if b and len(b) >= 3 and b[0].isalpha() and b[1:3].isdigit():
                    aisle = str(int(b[1:3]))
                    zone = zone or b[0]
            if not zone or not aisle:
                continue
            try:
                x, y = float(node.x), float(node.y)
            except Exception:
                continue
            groups[(zone, str(aisle))].append((nid, x, y))

        for (zone, aisle), rows in groups.items():
            if len(rows) < 2:
                continue
            xs = [r[1] for r in rows]; ys = [r[2] for r in rows]
            rx, ry = max(xs)-min(xs), max(ys)-min(ys)
            if ry >= rx:
                cx = median(xs)
                x1 = x2 = float(cx); y1, y2 = float(min(ys)), float(max(ys))
                orientation = "vertical"
            else:
                cy = median(ys)
                y1 = y2 = float(cy); x1, x2 = float(min(xs)), float(max(xs))
                orientation = "horizontal"
            # Avoid zero-length visuals when coordinates repeat heavily.
            if math.hypot(x2-x1, y2-y1) < 1e-6:
                continue
            g = AisleGeometry(
                id=f"AISLE::{zone}::{aisle}", zone=zone, aisle=aisle,
                x1=x1, y1=y1, x2=x2, y2=y2,
                orientation=orientation, bin_count=len(rows),
            )
            self.aisles[(zone, aisle)] = g
            for nid, _, _ in rows:
                self.node_to_aisle[nid] = (zone, aisle)

    def _node_point(self, location):
        try:
            nid = self.net.resolve_location(location, strict=True)
            n = self.net.nodes[nid]
            return nid, (float(n.x), float(n.y))
        except Exception:
            return None, None

    @staticmethod
    def _project(point, aisle: AisleGeometry):
        x, y = point
        if aisle.orientation == "vertical":
            return (aisle.x1, max(min(y, max(aisle.y1, aisle.y2)), min(aisle.y1, aisle.y2)))
        return (max(min(x, max(aisle.x1, aisle.x2)), min(aisle.x1, aisle.x2)), aisle.y1)

    @staticmethod
    def _dedupe(points):
        out=[]
        for p in points:
            if p is None: continue
            q=(float(p[0]), float(p[1]))
            if not out or math.hypot(q[0]-out[-1][0], q[1]-out[-1][1]) > 1e-6:
                out.append(q)
        return out

    def route_points(self, start, end):
        sn, sp = self._node_point(start); en, ep = self._node_point(end)
        if sp is None or ep is None:
            return []
        sg = self.aisles.get(self.node_to_aisle.get(sn))
        eg = self.aisles.get(self.node_to_aisle.get(en))

        # Same aisle: bin face -> aisle centerline -> along aisle -> bin face.
        if sg and eg and sg.id == eg.id:
            return self._dedupe([sp, self._project(sp, sg), self._project(ep, eg), ep])

        # Different aisles: project to each aisle and use the closest aisle
        # endpoints as an inferred cross-aisle. This is intentionally marked
        # as derived topology until floor-plan/CAD geometry is supplied.
        if sg and eg:
            sap = self._project(sp, sg); eap = self._project(ep, eg)
            pairs=[]
            for a in sg.endpoints:
                for b in eg.endpoints:
                    pairs.append((math.hypot(a[0]-sap[0],a[1]-sap[1]) +
                                  math.hypot(b[0]-eap[0],b[1]-eap[1]) +
                                  math.hypot(a[0]-b[0],a[1]-b[1]), a, b))
            _, se, ee = min(pairs, key=lambda x:x[0])
            return self._dedupe([sp, sap, se, ee, eap, ep])

        # One side is a logical anchor such as SHIPPING. Connect the anchor to
        # the nearest aisle endpoint and then travel down the aisle.
        g = sg or eg
        if g:
            bin_point = sp if sg else ep
            anchor = ep if sg else sp
            access = self._project(bin_point, g)
            endpoint = min(g.endpoints, key=lambda p: math.hypot(p[0]-anchor[0], p[1]-anchor[1]))
            pts = [bin_point, access, endpoint, anchor] if sg else [anchor, endpoint, access, bin_point]
            return self._dedupe(pts)

        return self._dedupe([sp, ep])

    def tour_points(self, locations):
        out=[]
        for a,b in zip(locations, locations[1:]):
            leg=self.route_points(a,b)
            if out and leg and out[-1] == leg[0]: leg=leg[1:]
            out.extend(leg)
        return out

    def layout(self):
        if self._layout_cache is not None:
            return self._layout_cache
        aisles=[{
            "id":g.id,"zone":g.zone,"aisle":g.aisle,
            "x1":g.x1,"y1":g.y1,"x2":g.x2,"y2":g.y2,
            "orientation":g.orientation,"bin_count":g.bin_count,
        } for g in self.aisles.values()]

        # Zone footprints are display geometry only.  They make the live twin
        # recognizable without changing the DES/routing authority.
        by_zone=defaultdict(list)
        for g in self.aisles.values():
            by_zone[g.zone].extend(g.endpoints)
        zones=[]
        for zone,pts in by_zone.items():
            xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
            if not xs or not ys: continue
            margin=18.0
            zones.append({
                "zone":zone,"min_x":min(xs)-margin,"max_x":max(xs)+margin,
                "min_y":min(ys)-margin,"max_y":max(ys)+margin,
                "aisle_count":sum(1 for g in self.aisles.values() if g.zone==zone),
            })

        # Rack blocks are bands alongside aisle centerlines. Width is a visual
        # convention, not a measured rack depth.
        rack_blocks=[]
        for g in self.aisles.values():
            rack_blocks.append({
                "id":f"RACK::{g.zone}::{g.aisle}::L", "zone":g.zone,"aisle":g.aisle,"side":"L",
                "x1":g.x1,"y1":g.y1,"x2":g.x2,"y2":g.y2,"orientation":g.orientation,
            })
            rack_blocks.append({
                "id":f"RACK::{g.zone}::{g.aisle}::R", "zone":g.zone,"aisle":g.aisle,"side":"R",
                "x1":g.x1,"y1":g.y1,"x2":g.x2,"y2":g.y2,"orientation":g.orientation,
            })

        # Inferred cross aisles: connect aisle ends that are spatially near one
        # another within a zone. These are explicitly marked DERIVED.
        cross_aisles=[]
        for zone in by_zone:
            gs=[g for g in self.aisles.values() if g.zone==zone]
            if len(gs)<2: continue
            # Build at most two cross-aisle sweeps from the low/high ends of
            # similarly oriented aisles. This avoids a dense all-to-all mesh.
            vertical=sum(1 for g in gs if g.orientation=="vertical") >= len(gs)/2
            if vertical:
                gs=sorted(gs,key=lambda g:(g.x1,g.y1))
                for side,name in [(0,"LOW"),(1,"HIGH")]:
                    pts=[]
                    for g in gs:
                        ends=sorted(g.endpoints,key=lambda p:p[1])
                        pts.append(ends[side])
                    if len(pts)>=2:
                        cross_aisles.append({"id":f"CROSS::{zone}::{name}","zone":zone,"points":[{"x":x,"y":y} for x,y in pts],"derived":True})
            else:
                gs=sorted(gs,key=lambda g:(g.y1,g.x1))
                for side,name in [(0,"LOW"),(1,"HIGH")]:
                    pts=[]
                    for g in gs:
                        ends=sorted(g.endpoints,key=lambda p:p[0])
                        pts.append(ends[side])
                    if len(pts)>=2:
                        cross_aisles.append({"id":f"CROSS::{zone}::{name}","zone":zone,"points":[{"x":x,"y":y} for x,y in pts],"derived":True})

        anchors=[]
        for logical,nid in getattr(self.net,"logical_anchors",{}).items():
            n=self.net.nodes.get(nid)
            if n is not None:
                anchors.append({"name":logical,"node_id":nid,"x":float(n.x),"y":float(n.y),"kind":"logical_anchor"})

        # Recognizable service areas from WMS naming conventions.  GRSTAGE is
        # shown as receiving/GR staging; SHIPPING nodes as outbound staging.
        service=[]
        seen=set()
        for nid,n in self.net.nodes.items():
            name=str((n.metadata or {}).get("storage_bin") or nid).upper()
            label=None; kind=None
            if "GRSTAGE" in name:
                label="RECEIVING / GR STAGE"; kind="receiving"
            elif "SHIPPING" in name:
                label="SHIPPING / STAGE"; kind="shipping"
            if not label: continue
            try: x=float(n.x); y=float(n.y)
            except Exception: continue
            # cluster visually by rounded coordinates to avoid dozens of labels
            key=(kind,round(x/40),round(y/40))
            if key in seen: continue
            seen.add(key)
            service.append({"name":label,"kind":kind,"node_id":nid,"x":x,"y":y})

        # Bounds belong to the floor geometry itself, not to active workers.
        # This allows the warehouse to render at simulation time 0 and when all
        # workers share the same dispatch/staging location.
        geom_points=[]
        for g in self.aisles.values():
            geom_points.extend(g.endpoints)
        for a in anchors:
            geom_points.append((a["x"],a["y"]))
        for a in service:
            geom_points.append((a["x"],a["y"]))
        if geom_points:
            xs=[p[0] for p in geom_points]; ys=[p[1] for p in geom_points]
            dx=max(xs)-min(xs); dy=max(ys)-min(ys)
            mx=max(20.0,dx*.04); my=max(20.0,dy*.04)
            bounds={"min_x":min(xs)-mx,"max_x":max(xs)+mx,"min_y":min(ys)-my,"max_y":max(ys)+my}
        else:
            bounds=None

        self._layout_cache = {
            "mode":"derived_wms_floor","fidelity":"DERIVED",
            "loaded": bool(aisles),
            "bounds": bounds,
            "counts": {
                "aisles": len(aisles),
                "zones": len(zones),
                "rack_blocks": len(rack_blocks),
                "cross_aisles": len(cross_aisles),
                "service_areas": len(service),
                "anchors": len(anchors),
            },
            "aisles":aisles,"zones":zones,"rack_blocks":rack_blocks,
            "cross_aisles":cross_aisles,"anchors":anchors,"service_areas":service,
        }
        return self._layout_cache
