from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from math import hypot
from typing import Any

from .spatial_master import _zone_value, get_storage_profile, get_aisle_profile


VALID_SIDES={"LEFT","RIGHT","CENTER"}

def _physical_aisle_id(anchor: dict[str,Any], index: int) -> str:
    explicit=str(anchor.get("physical_aisle_id") or "").strip()
    if explicit:
        return explicit
    aid=str(anchor.get("anchor_id") or f"AISLE-{index+1:03d}")
    return f"PA::{aid}"



def _pt(value: Any, name: str) -> tuple[float,float]:
    if isinstance(value, dict):
        return float(value["x"]), float(value["y"])
    if isinstance(value, (list,tuple)) and len(value)>=2:
        return float(value[0]), float(value[1])
    raise ValueError(f"{name} must contain x/y")


def _unit_geometry(start: tuple[float,float], end: tuple[float,float]):
    dx=end[0]-start[0]; dy=end[1]-start[1]
    length=hypot(dx,dy)
    if length <= 1e-9:
        raise ValueError("Anchor start and end must be different points")
    ux,uy=dx/length,dy/length
    # Mathematical left of the directed line. Designer can choose the directed
    # start/end anchors so LEFT/RIGHT stays visually explicit.
    px,py=-uy,ux
    return length,ux,uy,px,py


def _structure_index(master: dict[str,Any]) -> dict[str,dict[str,Any]]:
    return {str(x.get("structure_id")):x for x in master.get("storage_structures",[]) if x.get("structure_id")}


def _location_by_structure(master: dict[str,Any]) -> dict[str,list[dict[str,Any]]]:
    by={}
    for loc in master.get("locations",[]):
        ls=loc.get("logical_structure") or {}
        aisle=ls.get("aisle")
        if aisle is None: continue
        sid=f"ST:{loc.get('warehouse_number') or 'WH'}:{loc.get('storage_type') or 'NA'}:A{int(aisle):02d}"
        by.setdefault(sid,[]).append(loc)
    return by


def _selector_locations(master: dict[str,Any], selector: dict[str,Any]) -> list[dict[str,Any]]:
    strategy=str(selector.get("zone_strategy") or "NONE").upper()
    wanted_zone=str(selector.get("zone") or "")
    wanted_st=str(selector.get("storage_type") or "")
    wanted_aisle=selector.get("aisle")
    wanted_side=str(selector.get("side") or "").upper().strip()
    try:
        wanted_aisle=int(wanted_aisle) if wanted_aisle not in (None,"") else None
    except Exception:
        wanted_aisle=None
    out=[]
    for loc in master.get("locations",[]):
        if wanted_st and str(loc.get("storage_type") or "") != wanted_st:
            continue
        ls=(loc.get("logical_structure") or {})
        aisle=ls.get("aisle")
        if wanted_aisle is not None and aisle != wanted_aisle:
            continue
        if selector.get("filter_side") and wanted_side in {"LEFT","RIGHT"}:
            side=str(ls.get("side") or "").upper()
            if side not in {"LEFT","RIGHT"}:
                bay=ls.get("bay")
                try:
                    side="LEFT" if int(bay) % 2 else "RIGHT"
                except Exception:
                    side=""
            if side != wanted_side:
                continue
        if strategy != "NONE" and _zone_value({
            "explicit_zone":(loc.get("zone_candidates") or {}).get("EXPLICIT_ZONE"),
            "bin_prefix":(loc.get("zone_candidates") or {}).get("BIN_PREFIX"),
            "storage_section":(loc.get("zone_candidates") or {}).get("STORAGE_SECTION"),
        },strategy) != wanted_zone:
            continue
        out.append(loc)
    return out


def _anchor_targets(master: dict[str,Any], anchor: dict[str,Any], by_structure: dict[str,list[dict[str,Any]]]) -> list[dict[str,Any]]:
    targets=[]
    selectors=anchor.get("selectors") or []
    for idx,sel in enumerate(selectors):
        locs=_selector_locations(master,sel)
        label=str(sel.get("target_id") or f"SELECTOR-{idx+1}")
        targets.append({"id":label,"locations":locs,"side":str(sel.get("side") or "CENTER").upper(),"selector":sel})
    ids=[str(x) for x in (anchor.get("structure_ids") or ([anchor.get("structure_id")] if anchor.get("structure_id") else []))]
    sides={str(k):str(v).upper() for k,v in (anchor.get("side_by_structure") or {}).items()}
    for sid in ids:
        targets.append({"id":sid,"locations":by_structure.get(sid,[]),"side":sides.get(sid,str(anchor.get("side","CENTER")).upper()),"selector":None})
    return targets


def validate_layout_anchors(master: dict[str,Any], anchors: list[dict[str,Any]]) -> dict[str,Any]:
    structures=_structure_index(master)
    errors=[]; warnings=[]; covered=set()
    seen=set()
    for i,a in enumerate(anchors):
        aid=str(a.get("anchor_id") or f"A{i+1}")
        try:
            start=_pt(a.get("start"),f"{aid}.start"); end=_pt(a.get("end"),f"{aid}.end")
            _unit_geometry(start,end)
        except Exception as exc:
            errors.append(f"{aid}: {exc}"); continue
        selectors=a.get("selectors") or []
        ids=a.get("structure_ids") or ([a.get("structure_id")] if a.get("structure_id") else [])
        if not ids and not selectors:
            errors.append(f"{aid}: no hierarchy selector or structure_id(s)"); continue
        for j,sel in enumerate(selectors):
            key=f"SEL:{sel.get('zone_strategy','NONE')}:{sel.get('zone','')}:{sel.get('storage_type','')}:{sel.get('aisle','')}"
            locs=_selector_locations(master,sel)
            if not locs:
                errors.append(f"{aid}: hierarchy selector {j+1} matches no bins")
            else:
                covered.add(key)
            side=str(sel.get("side") or "CENTER").upper()
            if side not in VALID_SIDES:
                errors.append(f"{aid}: selector side must be LEFT, RIGHT or CENTER")
        for sid in ids:
            sid=str(sid)
            if sid not in structures:
                errors.append(f"{aid}: unknown structure {sid}")
            else:
                covered.add(sid)
            if (aid,sid) in seen:
                warnings.append(f"{aid}: duplicate structure {sid}")
            seen.add((aid,sid))
        sides=a.get("side_by_structure") or {}
        for sid,side in sides.items():
            if str(side).upper() not in VALID_SIDES:
                errors.append(f"{aid}: side for {sid} must be LEFT, RIGHT or CENTER")
    return {
        "valid":not errors,
        "errors":errors,
        "warnings":warnings,
        "covered_structures":len(covered),
        "total_structures":len(structures),
        "coverage_pct":round(100*len(covered)/max(1,len(structures)),2),
        "uncovered_structures":[sid for sid in structures if sid not in covered],
    }


def apply_layout_mapping(master: dict[str,Any], anchors: list[dict[str,Any]], default_face_offset: float=3.0,
                         default_level_height: float=4.0, generate_access_nodes: bool=True,
                         merge_existing: bool=True) -> dict[str,Any]:
    """Map inferred WMS structures to physical Designer geometry using human/AI anchors.

    An anchor is a directed service-aisle centerline. One or more inferred WMS
    structures can share it. Each structure can be assigned LEFT/RIGHT/CENTER.
    Bin physical coordinates are generated on the rack face; operational access
    points remain on the service centerline. No travel-edge ID is fabricated.
    """
    check=validate_layout_anchors(master,anchors)
    if not check["valid"]:
        raise ValueError("; ".join(check["errors"]))
    out=deepcopy(master)
    by_structure=_location_by_structure(out)
    anchor_records=[]; mapped_ids=set(); physical_aisles=[]

    for i,a in enumerate(anchors):
        aid=str(a.get("anchor_id") or f"ANCHOR-{i+1:03d}")
        start=_pt(a.get("start"),f"{aid}.start"); end=_pt(a.get("end"),f"{aid}.end")
        length,ux,uy,px,py=_unit_geometry(start,end)
        targets=_anchor_targets(out,a,by_structure)
        face_offset=float(a.get("rack_face_offset",default_face_offset))
        level_height=float(a.get("level_height",default_level_height))
        base_z=float(a.get("base_z",0.0))
        anchor_conf=float(a.get("confidence",0.99 if a.get("confirmed",False) else 0.90))
        confirmed=bool(a.get("confirmed",False))
        endpoint_semantics=str(a.get("endpoint_semantics","FIRST_LAST_CENTER")).upper()
        physical_aisle_id=_physical_aisle_id(a,i)
        aisle_capacity=max(1,int(a.get("aisle_capacity",1) or 1))
        passing_allowed=bool(a.get("passing_allowed",False))
        service_mode=str(a.get("service_mode") or "FORKLIFT").upper()
        aisle_width_ft=float(a.get("aisle_width_ft",0.0) or 0.0)

        target_ids=[]
        rack_face_geometry=[]
        for target in targets:
            sid=str(target.get("id"))
            target_ids.append(sid)
            locs=target.get("locations") or []
            if not locs: continue
            side=str(target.get("side") or "CENTER").upper()
            if side not in VALID_SIDES: side="CENTER"
            bay_values=sorted({int((x.get("logical_structure") or {}).get("bay")) for x in locs if (x.get("logical_structure") or {}).get("bay") is not None})
            level_values=sorted({int((x.get("logical_structure") or {}).get("level")) for x in locs if (x.get("logical_structure") or {}).get("level") is not None})
            bay_rank={v:j for j,v in enumerate(bay_values)}; level_rank={v:j for j,v in enumerate(level_values)}
            sign=1.0 if side=="LEFT" else (-1.0 if side=="RIGHT" else 0.0)
            for loc in locs:
                ls=loc.setdefault("logical_structure",{})
                bay=ls.get("bay"); level=ls.get("level")
                if bay is None: continue
                j=bay_rank[int(bay)]; n=max(1,len(bay_values))
                if endpoint_semantics=="RACK_EDGES":
                    t=(j+0.5)/n
                else:
                    t=0.5 if n==1 else j/(n-1)
                cx=start[0]+t*(end[0]-start[0]); cy=start[1]+t*(end[1]-start[1])
                bx=cx+sign*face_offset*px; by=cy+sign*face_offset*py
                z=base_z + level_rank.get(int(level),0)*level_height if level is not None else base_z
                ls["side"]=side
                loc["physical_geometry"]={"x":round(bx,4),"y":round(by,4),"z":round(z,4),"coordinate_space":str(a.get("coordinate_space","DESIGNER")),"xy_units":str(a.get("units","ft")),"z_units":str(a.get("z_units","ft"))}
                access=loc.setdefault("operational_access",{})
                access.update({"x":round(cx,4),"y":round(cy,4),"z":0.0,"status":"ACCESS_POINT_GENERATED","anchor_id":aid,"physical_aisle_id":physical_aisle_id})
                if generate_access_nodes:
                    access["access_node_id"]=access.get("access_node_id") or f"ACCESS::{loc.get('location_id') or loc.get('bin_name')}"
                access.setdefault("travel_edge_id",None)
                prior=float((loc.get("mapping") or {}).get("confidence",0.0) or 0.0)
                loc["mapping"]={**(loc.get("mapping") or {}),
                    "method":"USER_CONFIRMED" if confirmed else "LAYOUT_INFERRED",
                    "confidence":round(min(anchor_conf, max(prior,0.5)),3),
                    "status":"USER_CONFIRMED" if confirmed else "GEOMETRY_INFERRED",
                    "anchor_id":aid,
                    "structure_id":sid if target.get("selector") is None else None,
                    "hierarchy_selector":target.get("selector"),
                    "physical_aisle_id":physical_aisle_id,
                }
                mapped_ids.add(loc.get("location_id"))
            # Persist the exact physical rack rectangle used by Spatial Builder.
            # This is the visual source of truth for Designer; do not reconstruct it later from WMS extents.
            rack_depth_ft=float(a.get("rack_depth_ft",3.5) or 3.5)
            bay_pitch_ft=float(a.get("bay_pitch_ft",4.0) or 4.0)
            ftpp=float(((out.get("spatial_calibration") or {}).get("feet_per_px")) or 1.0)
            depth_px=max(1.0,rack_depth_ft/max(ftpp,1e-6)) if str(a.get("coordinate_space","DESIGNER")).upper()=="LAYOUT_IMAGE_PX" else rack_depth_ft
            side_sign=1.0 if side=="LEFT" else (-1.0 if side=="RIGHT" else 0.0)
            rs=(start[0]+side_sign*face_offset*px,start[1]+side_sign*face_offset*py)
            re=(end[0]+side_sign*face_offset*px,end[1]+side_sign*face_offset*py)
            dx=re[0]-rs[0]; dy=re[1]-rs[1]
            orientation="vertical" if abs(dy)>=abs(dx) else "horizontal"
            if orientation=="vertical":
                gx=(rs[0]+re[0])/2-depth_px/2; gy=min(rs[1],re[1]); gw=depth_px; gh=max(1.0,abs(dy))
            else:
                gx=min(rs[0],re[0]); gy=(rs[1]+re[1])/2-depth_px/2; gw=max(1.0,abs(dx)); gh=depth_px
            rack_face_geometry.append({
                "target_id":sid,"side":side,"x":round(gx,4),"y":round(gy,4),"w":round(gw,4),"h":round(gh,4),
                "orientation":orientation,"rack_depth_ft":rack_depth_ft,"bay_pitch_ft":bay_pitch_ft,
                "coordinate_space":str(a.get("coordinate_space","DESIGNER")),"units":str(a.get("units","ft")),
            })
            # update legacy candidate structure only when this target came from a structure_id.
            if target.get("selector") is None:
                for st in out.get("storage_structures",[]):
                    if st.get("structure_id")==sid:
                        st.update({"side":side,"layout_anchor_id":aid,"status":"USER_CONFIRMED" if confirmed else "GEOMETRY_INFERRED",
                                   "geometry":{"start":{"x":start[0],"y":start[1]},"end":{"x":end[0],"y":end[1]},"rack_face_offset":face_offset,"length":round(length,4)},
                                   "confidence":round(min(anchor_conf,float(st.get("confidence",1.0) or 1.0)),3)})
        physical_aisles.append({
            "physical_aisle_id":physical_aisle_id,
            "anchor_id":aid,
            "name":str(a.get("physical_aisle_name") or aid),
            "start":{"x":start[0],"y":start[1]},
            "end":{"x":end[0],"y":end[1]},
            "length":round(length,4),
            "capacity":aisle_capacity,
            "passing_allowed":passing_allowed,
            "service_mode":service_mode,
            "aisle_width_ft":aisle_width_ft or None,
            "rack_depth_ft":float(a.get("rack_depth_ft",3.5) or 3.5),
            "bay_pitch_ft":float(a.get("bay_pitch_ft",4.0) or 4.0),
            "level_height_ft":level_height,
            "rack_type":str(a.get("rack_type") or "Rack"),
            "coordinate_space":str(a.get("coordinate_space","DESIGNER")),
            "units":str(a.get("units","ft")),
            "rack_faces":[{"target_id":str(t.get("id")),"side":str(t.get("side") or "CENTER")} for t in targets],
            "rack_face_geometry":rack_face_geometry,
            "operational_rule":"INDEPENDENT_AISLE_RESOURCE",
            "shared_lock_scope":"THIS_AISLE_ONLY",
            "status":"USER_CONFIRMED" if confirmed else "GEOMETRY_INFERRED",
            "layout_evidence":dict(a.get("layout_evidence") or {}),
        })
        anchor_records.append({"anchor_id":aid,"physical_aisle_id":physical_aisle_id,"target_ids":target_ids,"selectors":a.get("selectors") or [],"structure_ids":a.get("structure_ids") or [],"start":{"x":start[0],"y":start[1]},"end":{"x":end[0],"y":end[1]},
                               "side_by_structure":a.get("side_by_structure") or {},"rack_face_offset":face_offset,"level_height":level_height,"confirmed":confirmed,
                               "aisle_capacity":aisle_capacity,"passing_allowed":passing_allowed,"service_mode":service_mode,"aisle_width_ft":aisle_width_ft or None,
                               "rack_depth_ft":float(a.get("rack_depth_ft",3.5) or 3.5),"bay_pitch_ft":float(a.get("bay_pitch_ft",4.0) or 4.0),
                               "rack_type":str(a.get("rack_type") or "Rack"),
                               "coordinate_space":str(a.get("coordinate_space","DESIGNER")),"units":str(a.get("units","ft")),
                               "layout_evidence":dict(a.get("layout_evidence") or {})})

    locations=out.get("locations",[])
    geometry_count=sum(1 for x in locations if (x.get("physical_geometry") or {}).get("x") is not None and (x.get("physical_geometry") or {}).get("y") is not None)
    access_count=sum(1 for x in locations if (x.get("operational_access") or {}).get("access_node_id"))
    existing_layout=(master.get("layout_mapping") or {}) if merge_existing else {}
    existing_anchor_records=list(existing_layout.get("anchors") or [])
    existing_physical_aisles=list(existing_layout.get("physical_aisles") or [])

    def _merge_records(existing, new, key):
        merged={str(x.get(key)):x for x in existing if x.get(key) is not None}
        order=[str(x.get(key)) for x in existing if x.get(key) is not None]
        for x in new:
            k=str(x.get(key))
            if k not in merged:
                order.append(k)
            merged[k]=x
        return [merged[k] for k in order]

    merged_anchors=_merge_records(existing_anchor_records, anchor_records, "anchor_id")
    merged_aisles=_merge_records(existing_physical_aisles, physical_aisles, "physical_aisle_id")
    out["layout_mapping"]={
        "version":"51.2B.8.9.5",
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "anchors":merged_anchors,
        "physical_aisles":merged_aisles,
        "operational_semantics":"Incremental aisle generation; every physical aisle is an independent DES resource.",
        "validation":check,
        "geometry_mapped_locations":geometry_count,
        "access_points_generated":access_count,
        "last_generation":{"anchors_processed":len(anchor_records),"physical_aisles_processed":len(physical_aisles)},
        "note":"travel_edge_id remains unresolved until access points are snapped to the authoritative Designer travel network",
    }
    out.setdefault("summary",{})["geometry_mapped"]=geometry_count
    out["summary"]["access_points_generated"]=access_count
    out["summary"]["physical_aisles"]=len(merged_aisles)
    out["publish_status"]="GEOMETRY_REVIEW_REQUIRED"
    return out


def spatial_mapping_rows(master: dict[str,Any]) -> list[dict[str,Any]]:
    rows=[]
    for loc in master.get("locations",[]):
        ls=loc.get("logical_structure") or {}; pg=loc.get("physical_geometry") or {}; oa=loc.get("operational_access") or {}; mp=loc.get("mapping") or {}
        rows.append({
            "location_id":loc.get("location_id"),"warehouse":loc.get("warehouse_number"),"storage_type":loc.get("storage_type"),"bin_name":loc.get("bin_name"),
            "aisle":ls.get("aisle"),"bay":ls.get("bay"),"level":ls.get("level"),"side":ls.get("side"),
            "x":pg.get("x"),"y":pg.get("y"),"z":pg.get("z"),"access_x":oa.get("x"),"access_y":oa.get("y"),
            "access_node_id":oa.get("access_node_id"),"travel_edge_id":oa.get("travel_edge_id"),"physical_aisle_id":oa.get("physical_aisle_id") or mp.get("physical_aisle_id"),"status":mp.get("status"),"method":mp.get("method"),"confidence":mp.get("confidence"),
        })
    return rows


def build_zone_block_plan(master: dict[str,Any], selector: dict[str,Any], aisle_model: str = "INDIVIDUAL",
                          pair_side_rule: str = "ODD_RIGHT_EVEN_LEFT") -> dict[str,Any]:
    """Build a deterministic physical-corridor plan from a WMS hierarchy selection.

    selector identifies a zone (optional); storage_type may be omitted so aisles can contain mixed types. `aisle_model` controls
    whether each WMS aisle is a physical service aisle (INDIVIDUAL) or whether
    adjacent WMS aisle values are rack faces sharing one service aisle (PAIRED).
    No X/Y is created here; this only prepares the hierarchy for drawing anchors.
    """
    strategy=str(selector.get("zone_strategy") or "NONE").upper()
    zone=str(selector.get("zone") or "")
    st=str(selector.get("storage_type") or "")
    base={"zone_strategy":strategy,"zone":zone,"storage_type":st}
    aisles=sorted({
        int((loc.get("logical_structure") or {}).get("aisle"))
        for loc in _selector_locations(master, base)
        if (loc.get("logical_structure") or {}).get("aisle") is not None
    })
    if not aisles:
        raise ValueError("The selected zone contains no inferred WMS aisles")
    mode=str(aisle_model or "INDIVIDUAL").upper()
    corridors=[]
    if mode in {"PAIRED","PAIRED_ADJACENT","ADJACENT_PAIRS"}:
        rule=str(pair_side_rule or "ODD_RIGHT_EVEN_LEFT").upper()
        for idx in range(0,len(aisles),2):
            vals=aisles[idx:idx+2]
            faces=[]
            for aisle in vals:
                if rule == "ODD_LEFT_EVEN_RIGHT":
                    side="LEFT" if aisle % 2 else "RIGHT"
                else:
                    side="RIGHT" if aisle % 2 else "LEFT"
                faces.append({"aisle":aisle,"side":side})
            corridors.append({"corridor_index":len(corridors)+1,"wms_aisles":vals,"faces":faces,"capacity":1,"passing_allowed":False,"operational_rule":"INDEPENDENT_AISLE_RESOURCE"})
        mode="PAIRED"
    else:
        corridors=[{"corridor_index":i+1,"wms_aisles":[a],"faces":[{"aisle":a,"side":"CENTER"}],"capacity":1,"passing_allowed":False,"operational_rule":"INDEPENDENT_AISLE_RESOURCE"} for i,a in enumerate(aisles)]
        mode="INDIVIDUAL"
    aisle_details=[]
    selected=_selector_locations(master,base)
    for aisle in aisles:
        locs=[x for x in selected if (x.get("logical_structure") or {}).get("aisle") == aisle]
        positions=sorted({int((x.get("logical_structure") or {}).get("bay")) for x in locs if (x.get("logical_structure") or {}).get("bay") is not None})
        levels=sorted({int((x.get("logical_structure") or {}).get("level")) for x in locs if (x.get("logical_structure") or {}).get("level") is not None})
        corridor=next((c for c in corridors if aisle in c.get("wms_aisles",[])),None)
        face=next((f for f in (corridor or {}).get("faces",[]) if f.get("aisle")==aisle),{})
        st_counts={}
        for x in locs:
            st=str(x.get("storage_type") or "UNSPECIFIED")
            st_counts[st]=st_counts.get(st,0)+1
        aisle_details.append({
            "aisle":aisle,"bin_count":len(locs),"position_count":len(positions),"level_count":len(levels),
            "positions":positions,"levels":levels,"storage_types":[{"storage_type":k,"bin_count":v} for k,v in sorted(st_counts.items())],
            "proposed_side":face.get("side"),
            "physical_corridor_index":(corridor or {}).get("corridor_index"),
            "paired_with":[x for x in (corridor or {}).get("wms_aisles",[]) if x != aisle],
        })
    return {
        "selector":base,
        "aisle_model":mode,
        "pair_side_rule":str(pair_side_rule or "ODD_RIGHT_EVEN_LEFT").upper(),
        "wms_aisles":aisles,
        "wms_aisle_count":len(aisles),
        "physical_corridor_count":len(corridors),
        "corridors":corridors,
        "aisle_details":aisle_details,
        "storage_profile":get_storage_profile(master,base),
        "note":"Multi-aisle/block selection is an authoring convenience only. Each generated physical aisle is independent operationally and receives its own capacity/lock semantics.",
    }


def generate_zone_block_anchors(master: dict[str,Any], selector: dict[str,Any], first_start: Any, first_end: Any,
                                last_start: Any, last_end: Any, aisle_model: str = "INDIVIDUAL",
                                pair_side_rule: str = "ODD_RIGHT_EVEN_LEFT", reverse_sequence: bool = False,
                                rack_face_offset: float = 12.0, level_height: float = 4.0,
                                coordinate_space: str = "LAYOUT_IMAGE_PX", units: str = "px",
                                confirmed: bool = False) -> dict[str,Any]:
    """Generate all service-aisle anchors in a zone/storage-type block from four points.

    The user marks the centerline of the first and last physical service aisles.
    Intermediate aisle centerlines are linearly interpolated. WMS hierarchy then
    generates bin positions/levels on each mapped rack face. This avoids drawing
    every aisle and every bin manually.
    """
    plan=build_zone_block_plan(master,selector,aisle_model=aisle_model,pair_side_rule=pair_side_rule)
    fs=_pt(first_start,"first_start"); fe=_pt(first_end,"first_end")
    ls=_pt(last_start,"last_start"); le=_pt(last_end,"last_end")
    _unit_geometry(fs,fe); _unit_geometry(ls,le)
    corridors=list(plan["corridors"])
    if reverse_sequence:
        corridors=list(reversed(corridors))
    n=len(corridors)
    anchors=[]
    for i,c in enumerate(corridors):
        t=0.5 if n==1 else i/(n-1)
        start={"x":round(fs[0]+t*(ls[0]-fs[0]),4),"y":round(fs[1]+t*(ls[1]-fs[1]),4)}
        end={"x":round(fe[0]+t*(le[0]-fe[0]),4),"y":round(fe[1]+t*(le[1]-fe[1]),4)}
        selectors=[]
        for face in c["faces"]:
            sel={**plan["selector"],"aisle":int(face["aisle"]),"side":face["side"],
                 "target_id":f"BLOCK:{plan['selector'].get('zone') or 'NOZONE'}:{plan['selector'].get('storage_type')}:A{int(face['aisle']):02d}"}
            selectors.append(sel)
        zone_token=str(plan["selector"].get("zone") or "NOZONE")
        st_token=str(plan["selector"].get("storage_type") or "NA")
        aisle_id=f"PA::{zone_token}::{st_token}::{c['corridor_index']:03d}"
        profile=plan.get("storage_profile") or {}
        anchors.append({
            "anchor_id":f"MULTI-AISLE-{c['corridor_index']:03d}","physical_aisle_id":aisle_id,"physical_aisle_name":f"{zone_token}/{st_token} Service Aisle {c['corridor_index']}","selectors":selectors,
            "start":start,"end":end,"rack_face_offset":float(rack_face_offset),"level_height":float(level_height),
            "aisle_capacity":1,"passing_allowed":False,"service_mode":str(profile.get("service_mode") or "FORKLIFT").upper(),"aisle_width_ft":float(profile.get("aisle_width_ft",0.0) or 0.0),
            "coordinate_space":coordinate_space,"units":units,"confirmed":bool(confirmed),
            "endpoint_semantics":"FIRST_LAST_CENTER","generated_from":"MULTI_AISLE_LAYOUT_INTERPOLATION",
        })
    return {"plan":plan,"anchors":anchors,"reverse_sequence":bool(reverse_sequence),"first_anchor":{"start":{"x":fs[0],"y":fs[1]},"end":{"x":fe[0],"y":fe[1]}},"last_anchor":{"start":{"x":ls[0],"y":ls[1]},"end":{"x":le[0],"y":le[1]}}}




def build_aisle_modules(master: dict[str,Any], selector: dict[str,Any], aisle_model: str = "INDIVIDUAL",
                        pair_side_rule: str = "ODD_RIGHT_EVEN_LEFT") -> dict[str,Any]:
    """Build one placeable module per WMS aisle.

    A WMS aisle is the authoring/placement object. Rack faces are derived from
    each bin's logical side (normally supplied by the confirmed Spatial Rule
    Profile; position parity is used as a safe fallback). Storage type remains
    post-build composition metadata.
    """
    plan=build_zone_block_plan(master,selector,aisle_model="INDIVIDUAL",pair_side_rule=pair_side_rule)
    modules=[]
    zone=str(plan["selector"].get("zone") or "NOZONE")
    for idx,aisle in enumerate(plan.get("wms_aisles",[]),1):
        aisle=int(aisle)
        sel={"zone_strategy":plan["selector"].get("zone_strategy","NONE"),
             "zone":plan["selector"].get("zone","") or "","aisle":aisle}
        locs=_selector_locations(master,sel)
        type_counts={}; type_positions={}; type_levels={}
        positions=sorted({int((x.get("logical_structure") or {}).get("bay")) for x in locs if (x.get("logical_structure") or {}).get("bay") is not None})
        levels=sorted({int((x.get("logical_structure") or {}).get("level")) for x in locs if (x.get("logical_structure") or {}).get("level") is not None})
        side_locs={"LEFT":[],"RIGHT":[]}
        for x in locs:
            ls=x.get("logical_structure") or {}
            side=str(ls.get("side") or "").upper()
            if side not in side_locs:
                try: side="LEFT" if int(ls.get("bay")) % 2 else "RIGHT"
                except Exception: side=""
            if side in side_locs: side_locs[side].append(x)
            st=str(x.get("storage_type") or "UNSPECIFIED")
            type_counts[st]=type_counts.get(st,0)+1
            if ls.get("bay") is not None: type_positions.setdefault(st,set()).add(int(ls["bay"]))
            if ls.get("level") is not None: type_levels.setdefault(st,set()).add(int(ls["level"]))
        faces=[]
        for side in ("LEFT","RIGHT"):
            rows=side_locs[side]
            if not rows: continue
            fpos=sorted({int((x.get("logical_structure") or {}).get("bay")) for x in rows if (x.get("logical_structure") or {}).get("bay") is not None})
            flvl=sorted({int((x.get("logical_structure") or {}).get("level")) for x in rows if (x.get("logical_structure") or {}).get("level") is not None})
            local_types={}
            for x in rows:
                st=str(x.get("storage_type") or "UNSPECIFIED"); local_types[st]=local_types.get(st,0)+1
            faces.append({
                "wms_aisle":aisle,"side":side,"bin_count":len(rows),"positions":fpos,"levels":flvl,
                "bins":[str(x.get("bin_name") or "") for x in rows],
                "storage_types":[{"storage_type":k,"bin_count":v} for k,v in sorted(local_types.items())],
                "selector":{**sel,"side":side,"filter_side":True,"target_id":f"MODULE:{zone}:A{aisle:02d}:{side}"},
            })
        composition=[]
        for st,count in sorted(type_counts.items()):
            composition.append({"storage_type":st,"bin_count":count,"positions":sorted(type_positions.get(st,set())),
                                "levels":sorted(type_levels.get(st,set()))})
        aisle_profile=get_aisle_profile(master,{"zone_strategy":plan["selector"].get("zone_strategy","NONE"),"zone":plan["selector"].get("zone","") or "","aisle":aisle}) or {}
        bay_pitch=float(aisle_profile.get("bay_pitch_ft",4.0) or 4.0)
        rack_depth=float(aisle_profile.get("rack_depth_ft",3.5) or 3.5)
        level_height=float(aisle_profile.get("level_height_ft",4.0) or 4.0)
        aisle_width=float(aisle_profile.get("aisle_width_ft",12.0) or 12.0)
        service_modes=[str(aisle_profile.get("service_mode") or "FORKLIFT").upper()]
        modules.append({
            "module_id":f"AM::{zone}::A{aisle:02d}","name":f"{zone} WMS Aisle {aisle:02d}",
            "primary_wms_aisle":aisle,"wms_aisles":[aisle],"zone":plan["selector"].get("zone") or "",
            "storage_type":"MIXED" if len(type_counts)>1 else next(iter(type_counts),"UNSPECIFIED"),
            "storage_type_composition":composition,"aisle_profile":aisle_profile,
            "corridor_index":idx,"physical_aisle_id":f"PA::{zone}::A{aisle:02d}",
            "faces":faces,"face_count":len(faces),"bin_count":len(locs),
            "position_count":len(positions),"level_count":len(levels),
            "left_bin_count":len(side_locs["LEFT"]),"right_bin_count":len(side_locs["RIGHT"]),
            "dimensions_ft":{"length":round(max(1,len(positions))*bay_pitch,3),"rack_depth":rack_depth,
                             "aisle_width":aisle_width,"height":round(max(1,len(levels))*level_height,3)},
            "storage_profile":aisle_profile or None,"service_mode":" / ".join(service_modes),"capacity":1,"passing_allowed":False,
            "placement_status":"UNPLACED","profile_status":"ASSIGNED" if aisle_profile else "DEFAULT_PHYSICAL_PROFILE",
        })
    requested_mode=str(aisle_model or "INDIVIDUAL").upper()
    if requested_mode in {"PAIRED","PAIRED_ADJACENT","ADJACENT_PAIRS"}:
        # Legacy compatibility only. The product UI no longer uses paired WMS
        # aisles; it always uses one WMS aisle as one placement object.
        legacy=[]
        rule=str(pair_side_rule or "ODD_RIGHT_EVEN_LEFT").upper()
        for pi in range(0,len(modules),2):
            pair=modules[pi:pi+2]
            faces=[]; type_counts={}; type_positions={}; type_levels={}; total_bins=0; max_pos=0; max_lvl=0
            for im in pair:
                a=int(im["primary_wms_aisle"]); side=("LEFT" if a%2 else "RIGHT") if rule=="ODD_LEFT_EVEN_RIGHT" else ("RIGHT" if a%2 else "LEFT")
                sel={"zone_strategy":plan["selector"].get("zone_strategy","NONE"),"zone":plan["selector"].get("zone","") or "","aisle":a}
                rows=_selector_locations(master,sel); pos=sorted({int((x.get("logical_structure") or {}).get("bay")) for x in rows if (x.get("logical_structure") or {}).get("bay") is not None}); lvl=sorted({int((x.get("logical_structure") or {}).get("level")) for x in rows if (x.get("logical_structure") or {}).get("level") is not None})
                local={}
                for x in rows:
                    st=str(x.get("storage_type") or "UNSPECIFIED"); local[st]=local.get(st,0)+1; type_counts[st]=type_counts.get(st,0)+1
                    ls=x.get("logical_structure") or {}
                    if ls.get("bay") is not None:type_positions.setdefault(st,set()).add(int(ls["bay"]))
                    if ls.get("level") is not None:type_levels.setdefault(st,set()).add(int(ls["level"]))
                faces.append({"wms_aisle":a,"side":side,"bin_count":len(rows),"positions":pos,"levels":lvl,"bins":[str(x.get("bin_name") or "") for x in rows],"storage_types":[{"storage_type":k,"bin_count":v} for k,v in sorted(local.items())],"selector":{**sel,"side":side,"target_id":f"LEGACY:{zone}:A{a:02d}:{side}"}})
                total_bins+=len(rows);max_pos=max(max_pos,len(pos));max_lvl=max(max_lvl,len(lvl))
            comp=[]; profs_by={}; profs=[]
            for st,cnt in sorted(type_counts.items()):
                pr=get_storage_profile(master,{"zone_strategy":plan["selector"].get("zone_strategy","NONE"),"zone":plan["selector"].get("zone","") or "","storage_type":st})
                if pr:profs_by[st]=pr;profs.append(pr)
                comp.append({"storage_type":st,"bin_count":cnt,"positions":sorted(type_positions.get(st,set())),"levels":sorted(type_levels.get(st,set())),"profile_assigned":bool(pr)})
            bp=max([float(x.get("bay_pitch_ft",4) or 4) for x in profs] or [4]); lh=max([float(x.get("level_height_ft",4) or 4) for x in profs] or [4]); rd=max([float(x.get("rack_depth_ft",3.5) or 3.5) for x in profs] or [3.5]); aw=max([float(x.get("aisle_width_ft",12) or 12) for x in profs] or [12])
            vals=[int(x["primary_wms_aisle"]) for x in pair]; primary=vals[0]
            legacy.append({"module_id":f"AM::{zone}::LEGACY::{pi//2+1:03d}","name":f"{zone} WMS Aisle {primary:02d}"+(f" + {vals[1]:02d}" if len(vals)>1 else ""),"primary_wms_aisle":primary,"wms_aisles":vals,"zone":plan["selector"].get("zone") or "","storage_type":"MIXED" if len(type_counts)>1 else next(iter(type_counts),"UNSPECIFIED"),"storage_type_composition":comp,"storage_profiles_by_type":profs_by,"corridor_index":pi//2+1,"physical_aisle_id":f"PA::{zone}::LEGACY::{pi//2+1:03d}","faces":faces,"face_count":len(faces),"bin_count":total_bins,"position_count":max_pos,"level_count":max_lvl,"dimensions_ft":{"length":round(max(1,max_pos)*bp,3),"rack_depth":rd,"aisle_width":aw,"height":round(max(1,max_lvl)*lh,3)},"storage_profile":None,"service_mode":"FORKLIFT","capacity":1,"passing_allowed":False,"placement_status":"UNPLACED","profile_status":"POST_BUILD_REVIEW"})
        return {"selector":plan["selector"],"aisle_model":"PAIRED","modules":legacy,"summary":{"modules":len(legacy),"bins":sum(m["bin_count"] for m in legacy),"rack_faces":sum(m["face_count"] for m in legacy)},"note":"Legacy paired mode retained for backward compatibility; current UI uses one WMS aisle per placement."}
    return {"selector":plan["selector"],"aisle_model":"INDIVIDUAL","modules":modules,
            "summary":{"modules":len(modules),"bins":sum(m["bin_count"] for m in modules),"rack_faces":sum(m["face_count"] for m in modules)},
            "note":"One WMS aisle is one placement object. LEFT/RIGHT rack faces are derived from confirmed bin rules; storage profiles are applied after aisle construction."}

def module_anchor(module: dict[str,Any], start: Any, end: Any, coordinate_space: str = "LAYOUT_IMAGE_PX",
                  units: str = "px", confirmed: bool = False, layout_evidence: dict[str,Any] | None = None) -> dict[str,Any]:
    """Convert a selected aisle module + two placement points into a normal layout anchor."""
    s=_pt(start,"start"); e=_pt(end,"end"); _unit_geometry(s,e)
    profile=module.get("aisle_profile") or module.get("storage_profile") or {}
    dims=module.get("dimensions_ft") or {}
    rack_depth=float(profile.get("rack_depth_ft",dims.get("rack_depth",3.5)) or 3.5)
    bay_pitch=float(profile.get("bay_pitch_ft",4.0) or 4.0)
    level_height=float(profile.get("level_height_ft",4.0) or 4.0)
    aisle_width=float(profile.get("aisle_width_ft",dims.get("aisle_width",12.0)) or 12.0)
    face_offset=float(module.get("rack_face_offset") or max(8.0,rack_depth*2.0))
    return {
        "anchor_id":f"MODULE-PLACE::{module.get('module_id')}",
        "physical_aisle_id":module.get("physical_aisle_id"),
        "physical_aisle_name":module.get("name"),
        "module_id":module.get("module_id"),
        "selectors":[dict(f.get("selector") or {}) for f in module.get("faces",[])],
        "start":{"x":s[0],"y":s[1]},"end":{"x":e[0],"y":e[1]},
        "rack_face_offset":face_offset,"level_height":level_height,
        "rack_depth_ft":rack_depth,"bay_pitch_ft":bay_pitch,"rack_type":str(profile.get("rack_type") or "Rack"),
        "aisle_capacity":1,"passing_allowed":False,"service_mode":module.get("service_mode","FORKLIFT"),
        "aisle_width_ft":aisle_width,
        "coordinate_space":coordinate_space,"units":units,"confirmed":bool(confirmed),
        "endpoint_semantics":"FIRST_LAST_CENTER","generated_from":"PARAMETRIC_AISLE_MODULE_PLACEMENT",
        "layout_evidence":dict(layout_evidence or {}),
    }

def build_designer_handoff(master: dict[str,Any]) -> dict[str,Any]:
    """Compile mapped Spatial Master geometry into Designer semantic objects.

    Physical rack identity is storage-type agnostic.  One physical rack face is
    created per physical aisle + side.  Storage type remains a bin attribute and
    is exposed only as composition metadata on the rack face.
    """
    lm=master.get("layout_mapping") or {}
    aisles=lm.get("physical_aisles") or []
    if not aisles:
        raise ValueError("No mapped physical aisles exist. Generate Spatial Master geometry first.")
    aisle_by_id={str(a.get("physical_aisle_id")):a for a in aisles if a.get("physical_aisle_id")}
    groups={}
    for loc in master.get("locations",[]):
        oa=loc.get("operational_access") or {}; mp=loc.get("mapping") or {}; ls=loc.get("logical_structure") or {}
        paid=str(oa.get("physical_aisle_id") or mp.get("physical_aisle_id") or "")
        if not paid or paid not in aisle_by_id: continue
        side=str(ls.get("side") or "CENTER").upper()
        wms_aisle=ls.get("aisle")
        key=(paid,str(wms_aisle if wms_aisle is not None else ""),side)
        groups.setdefault(key,[]).append(loc)
    rack_faces=[]
    for idx,((paid,wms_aisle,side),locs) in enumerate(sorted(groups.items()),1):
        bays=sorted({int((x.get("logical_structure") or {}).get("bay")) for x in locs if (x.get("logical_structure") or {}).get("bay") is not None})
        levels=sorted({int((x.get("logical_structure") or {}).get("level")) for x in locs if (x.get("logical_structure") or {}).get("level") is not None})
        type_counts={}
        positions=[]
        for loc in locs:
            ls=loc.get("logical_structure") or {}; pg=loc.get("physical_geometry") or {}; oa=loc.get("operational_access") or {}
            st=str(loc.get("storage_type") or "UNSPECIFIED")
            type_counts[st]=type_counts.get(st,0)+1
            if pg.get("x") is None or pg.get("y") is None: continue
            positions.append({
                "location_id":loc.get("location_id"),"bin_name":loc.get("bin_name"),
                "warehouse_number":loc.get("warehouse_number"),"storage_type":loc.get("storage_type"),
                "wms_aisle":ls.get("aisle"),"wms_bay":ls.get("bay"),"wms_level":ls.get("level"),"side":side,
                "x":pg.get("x"),"y":pg.get("y"),"z":pg.get("z",0),
                "access_x":oa.get("x"),"access_y":oa.get("y"),"access_node_id":oa.get("access_node_id"),
            })
        aisle=aisle_by_id.get(paid) or {}
        physical_profile={
            "rack_type":str(aisle.get("rack_type") or "Rack"),
            "rack_depth_ft":float(aisle.get("rack_depth_ft") or 3.5),
            "bay_pitch_ft":float(aisle.get("bay_pitch_ft") or 4.0),
            "level_height_ft":float(aisle.get("level_height_ft") or 4.0),
            "aisle_width_ft":float(aisle.get("aisle_width_ft") or 12.0),
            "service_mode":str(aisle.get("service_mode") or "FORKLIFT").upper(),
        }
        exact_geom=next((g for g in (aisle.get("rack_face_geometry") or []) if str(g.get("side") or "").upper()==side),None)
        rack_faces.append({
            "rack_face_id":f"RF::{paid}::A{wms_aisle or 'NA'}::{side}",
            "physical_aisle_id":paid,"wms_aisle":wms_aisle,"side":side,
            "bay_values":bays,"level_values":levels,"bin_count":len(positions),"bins":positions,
            "storage_type_composition":[{"storage_type":k,"bin_count":v} for k,v in sorted(type_counts.items())],
            "physical_profile":physical_profile,"geometry":deepcopy(exact_geom) if exact_geom else None,
        })
    path_objects=[]; control_objects=[]
    for a in aisles:
        paid=str(a.get("physical_aisle_id"))
        start=a.get("start") or {}; end=a.get("end") or {}
        path_objects.append({
            "id":f"PATH::{paid}","physical_aisle_id":paid,"name":a.get("name") or paid,
            "points":[[float(start.get("x",0)),float(start.get("y",0))],[float(end.get("x",0)),float(end.get("y",0))]],
            "service_mode":str(a.get("service_mode") or "FORKLIFT").upper(),"capacity":max(1,int(a.get("capacity",1) or 1)),
            "passing_allowed":bool(a.get("passing_allowed",False)),"aisle_width_ft":a.get("aisle_width_ft"),
        })
        control_objects.append({
            "id":f"CONTROL::{paid}","physical_aisle_id":paid,"name":f"Controlled {a.get('name') or paid}",
            "capacity":max(1,int(a.get("capacity",1) or 1)),"passing_allowed":bool(a.get("passing_allowed",False)),
            "service_mode":str(a.get("service_mode") or "FORKLIFT").upper(),"aisle_width_ft":a.get("aisle_width_ft"),
        })
    return {
        "schema":"spatial-master-designer-handoff-v1",
        "version":"51.2B.8.9.5",
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "warehouse":master.get("warehouse") or master.get("warehouse_number") or "",
        "coordinate_space":"LAYOUT_IMAGE_PX",
        "paths":path_objects,
        "traffic_controls":control_objects,
        "rack_faces":rack_faces,
        "summary":{"physical_aisles":len(path_objects),"rack_faces":len(rack_faces),"bins":sum(x.get("bin_count",0) for x in rack_faces)},
        "note":"Storage type is bin metadata only. Physical rack faces are grouped by physical aisle + side. Designer uses calibrated feet_per_px for physical dimensions.",
    }

def build_designer_project(master: dict[str,Any], *, feet_per_px: float = 1.0,
                           canvas_width_px: float | None = None, canvas_height_px: float | None = None,
                           background: dict[str,Any] | None = None) -> dict[str,Any]:
    """Compile Spatial Master into the Designer's native warehouse project schema.

    This is intentionally a *Designer seed project*: WMS-owned aisle/rack/bin geometry
    is materialized as native Designer objects, while main/cross travel networks and
    operational objects remain for Designer authoring.  No fake trunk connectivity is
    invented by the compiler.
    """
    handoff=build_designer_handoff(master)
    ftpp=max(0.0001,float(feet_per_px or 1.0))
    all_points=[]
    for p in handoff.get("paths",[]):
        all_points.extend(p.get("points") or [])
    for rf in handoff.get("rack_faces",[]):
        all_points.extend([[b.get("x"),b.get("y")] for b in (rf.get("bins") or []) if b.get("x") is not None and b.get("y") is not None])
    xs=[float(p[0]) for p in all_points if p and len(p)>=2]
    ys=[float(p[1]) for p in all_points if p and len(p)>=2]
    inferred_w=max(xs,default=1000.0)+50.0
    inferred_h=max(ys,default=650.0)+50.0
    width_px=max(100.0,float(canvas_width_px or inferred_w))
    height_px=max(100.0,float(canvas_height_px or inferred_h))

    def mode_of(v: Any) -> str:
        m=str(v or "FORKLIFT").lower()
        return "walk" if m in {"picker","manual"} else "amr" if m=="agv" else m

    paths=[]; controls=[]; path_by_aisle={}
    for p in handoff.get("paths",[]):
        paid=str(p.get("physical_aisle_id") or "")
        mode=mode_of(p.get("service_mode"))
        obj={
            "id":str(p.get("id") or f"PATH::{paid}"),"type":"path","name":p.get("name") or paid,
            "points":[[float(q[0]),float(q[1])] for q in (p.get("points") or [])],"modes":[mode],"direction":"both",
            "width_ft":float(p.get("aisle_width_ft") or 4),"capacity":max(1,int(p.get("capacity") or 1)),
            "speed_ft_s":6 if mode=="forklift" else 4,"cost_multiplier":1,"enabled":True,"network_role":"aisle",
            "physical_aisle_id":paid,"source":"SPATIAL_MASTER","managed_by":"SPATIAL_MASTER",
        }
        paths.append(obj); path_by_aisle[paid]=obj
        pts=obj["points"]
        if len(pts)>=2:
            px_half=max(2.0,(float(p.get("aisle_width_ft") or 4)/ftpp)/2)
            xvals=[q[0] for q in pts]; yvals=[q[1] for q in pts]
            controls.append({
                "id":f"CONTROL::{paid}","type":"traffic_control","name":f"Controlled {obj['name']}",
                "x":min(xvals)-px_half,"y":min(yvals)-px_half,
                "w":max(2.0,max(xvals)-min(xvals)+2*px_half),"h":max(2.0,max(yvals)-min(yvals)+2*px_half),
                "mode":mode,"capacity":max(1,int(p.get("capacity") or 1)),"direction":"both","queue_policy":"FIFO",
                "clearance_seconds":0,"enabled":True,"physical_aisle_id":paid,"source":"SPATIAL_MASTER","managed_by":"SPATIAL_MASTER",
            })

    racks=[]
    for rf in handoff.get("rack_faces",[]):
        bins=[b for b in (rf.get("bins") or []) if b.get("x") is not None and b.get("y") is not None]
        if not bins: continue
        xs=[float(b["x"]) for b in bins]; ys=[float(b["y"]) for b in bins]
        profile=rf.get("physical_profile") or {}
        exact=rf.get("geometry") or {}
        if all(exact.get(k) is not None for k in ("x","y","w","h")):
            x=float(exact["x"]); y=float(exact["y"]); w=float(exact["w"]); h=float(exact["h"])
            vertical=str(exact.get("orientation") or "").lower()=="vertical" if exact.get("orientation") else h>=w
        else:
            depth_px=max(4.0,float(profile.get("rack_depth_ft") or 3.5)/ftpp)
            bay_px=max(3.0,float(profile.get("bay_pitch_ft") or 4.0)/ftpp)
            vertical=(max(ys)-min(ys)) >= (max(xs)-min(xs))
            if vertical:
                x=(min(xs)+max(xs))/2-depth_px/2; y=min(ys)-bay_px/2; w=depth_px; h=max(bay_px,max(ys)-min(ys)+bay_px)
            else:
                x=min(xs)-bay_px/2; y=(min(ys)+max(ys))/2-depth_px/2; w=max(bay_px,max(xs)-min(xs)+bay_px); h=depth_px
        bay_values=sorted({int(b["wms_bay"]) for b in bins if b.get("wms_bay") is not None})
        level_values=sorted({int(b["wms_level"]) for b in bins if b.get("wms_level") is not None})
        bay_index={v:i+1 for i,v in enumerate(bay_values)}; level_index={v:i+1 for i,v in enumerate(level_values)}
        paid=str(rf.get("physical_aisle_id") or "")
        path=path_by_aisle.get(paid) or {}; pts=path.get("points") or []
        if pts:
            ac=[sum(q[0] for q in pts)/len(pts),sum(q[1] for q in pts)/len(pts)]
        else: ac=[x+w/2,y+h/2]
        center=[x+w/2,y+h/2]
        service_a=(ac[0]<=center[0]) if vertical else (ac[1]<=center[1])
        mode=mode_of(profile.get("service_mode") or (path.get("modes") or ["forklift"])[0])
        actual_bins=[]
        access_by_bay={}
        for b in bins:
            wi=int(b.get("wms_bay")); li=int(b.get("wms_level")); bi=bay_index[wi]; lvl=level_index[li]
            actual_bins.append({
                "id":f"BIN:{rf.get('rack_face_id')}:B{bi}:L{lvl}","rack_id":str(rf.get("rack_face_id")),
                "rack_name":f"A{str(rf.get('wms_aisle') or '').zfill(2)} {rf.get('side') or ''}".strip(),
                "bay":bi,"level":lvl,"generated_name":str(b.get("bin_name") or b.get("location_id")),
                "bin_name":str(b.get("bin_name") or b.get("location_id")),"source_system":"WMS",
                "warehouse_number":str(b.get("warehouse_number") or ""),"storage_type":str(b.get("storage_type") or ""),
                "location_id":b.get("location_id"),"wms_aisle":b.get("wms_aisle"),"wms_bay":b.get("wms_bay"),
                "wms_level":b.get("wms_level"),"physical_aisle_id":paid,"access_node_id":b.get("access_node_id"),
                "managed_by":"SPATIAL_MASTER",
            })
            if bi not in access_by_bay and b.get("access_x") is not None and b.get("access_y") is not None:
                access_by_bay[bi]=b
        side_label="A" if service_a else "B"
        access_points=[]
        for bi,b in sorted(access_by_bay.items()):
            access_points.append({
                "id":f"{rf.get('rack_face_id')}-B{bi:02d}-{side_label}","rack_id":str(rf.get("rack_face_id")),
                "bay":bi,"side":side_label,"path_id":str(path.get("id") or f"PATH::{paid}"),
                "point":[float(b.get("access_x")),float(b.get("access_y"))],"rack_point":[float(b.get("x")),float(b.get("y"))],
                "levels":max(1,len(level_values)),"modes":[mode],"source":"SPATIAL_MASTER",
            })
        racks.append({
            "id":str(rf.get("rack_face_id")),"type":"rack",
            "name":f"A{str(rf.get('wms_aisle') or '').zfill(2)} {rf.get('side') or ''}".strip(),
            "x":x,"y":y,"w":w,"h":h,"rack_type":profile.get("rack_type") or "Rack",
            "bays":max(1,len(bay_values)),"levels":max(1,len(level_values)),"orientation":"vertical" if vertical else "horizontal",
            "service_enabled":True,"side_a":mode if service_a else "none","side_b":"none" if service_a else mode,
            "auto_access":True,"access_distance_ft":max(5.0,float(profile.get("aisle_width_ft") or 12)),
            "access_points":access_points,"bins":actual_bins,"sparse_bins":True,"wms_managed_bins":True,
            "physical_aisle_id":paid,"wms_aisle":rf.get("wms_aisle"),"storage_type_composition":rf.get("storage_type_composition") or [],
            "source":"SPATIAL_MASTER","managed_by":"SPATIAL_MASTER","bay_values":bay_values,"level_values":level_values,
        })

    warehouse_name=str(master.get("warehouse") or master.get("warehouse_number") or "Warehouse")
    wh_id=f"wh_spatial_{warehouse_name.lower().replace(' ','_')}"
    layout={
        "version":"warehouse-layout-v2.2","name":warehouse_name,
        "canvas":{"width_px":width_px,"height_px":height_px,"feet_per_px":ftpp,"width_ft":width_px*ftpp,"height_ft":height_px*ftpp},
        "background":deepcopy(background) if background else None,"zones":[],"racks":racks,"walls":[],"paths":paths,"stations":[],
        "transfers":[],"operational_zones":[],"traffic_controls":controls,"connectors":[],"no_connect_crossings":[],
        "bin_mapping":{"version":2,"last_import":datetime.now(timezone.utc).isoformat(),"source_file":"Spatial Master",
                       "mapped_count":sum(len(r.get("bins") or []) for r in racks),"unmatched_count":0},
        "spatial_import":{"schema":"spatial-master-designer-project-v1","source_master_version":master.get("version"),
                          "generated_at":datetime.now(timezone.utc).isoformat(),"network_status":"AISLE_NETWORK_ONLY",
                          "requires_trunk_connections":True,"requires_scale_confirmation":True,
                          "physical_aisles":len(paths),"rack_faces":len(racks)},
    }
    wh={
        "id":wh_id,"name":warehouse_name,"layout":layout,
        "demand":{"orders_per_hour":60,"avg_lines_per_order":3,"units_per_line":1,"shift_hours":8,"release_mode":"continuous"},
        "supply":{"pickers":4,"packers":2,"forklifts":2,"forklift_speed_ft_s":6,"forklift_efficiency":1,
                  "forklift_cost_per_hour":0,"amrs":0,"conveyor_speed_ft_s":1.5,"picker_speed_ft_s":4},
        "scenarios":[{"id":"base","name":"Base","demand_overrides":{},"supply_overrides":{}}],"active_scenario_id":"base","last_applied_at":None,
    }
    return {
        "schema":"warehouse-simulation-project-v1","name":f"{warehouse_name} Spatial Designer Project",
        "warehouses":[wh],"active_warehouse_id":wh_id,
        "spatial_compilation":{"schema":"spatial-to-designer-compiler-v1","generated_at":datetime.now(timezone.utc).isoformat(),
                               "source":"SPATIAL_MASTER","summary":{"physical_aisles":len(paths),"rack_faces":len(racks),
                               "bins":sum(len(r.get('bins') or []) for r in racks)},
                               "designer_next_step":"Connect aisle endpoints to authoritative main/cross travel network, confirm drawing scale, then validate."},
    }
