from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Iterable
import csv
import io
import json
import re


SPATIAL_STATUSES = {"UNMAPPED", "STRUCTURE_INFERRED", "GEOMETRY_INFERRED", "USER_CONFIRMED"}
MAPPING_METHODS = {"WMS_INFERRED", "LAYOUT_INFERRED", "PATTERN_MATCHED", "USER_CONFIRMED", "MANUAL"}


def _key(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").strip().lower())


def _pick(row: dict[str, Any], *names: str, default: str = "") -> str:
    norm = {_key(k): v for k, v in row.items()}
    for name in names:
        v = norm.get(_key(name))
        if v is not None and str(v).strip() != "":
            return str(v).strip()
    return default


def _int_or_none(v: Any) -> int | None:
    if v is None or str(v).strip() == "":
        return None
    try:
        return int(float(str(v).strip()))
    except Exception:
        m = re.search(r"\d+", str(v))
        return int(m.group()) if m else None


def _split_alpha_numeric(bin_name: str) -> tuple[str, str, str]:
    s = str(bin_name or "").strip()
    m = re.match(r"^([^0-9]*)([0-9]+)(.*)$", s)
    if not m:
        return s, "", ""
    return m.group(1), m.group(2), m.group(3)


def _partition_digits(digits: str, widths: tuple[int, int, int] | None = None) -> tuple[str, str, str] | None:
    if not digits:
        return None
    if widths:
        a,b,c=widths
        if a+b+c != len(digits):
            return None
        return digits[:a], digits[a:a+b], digits[a+b:]
    # WMS-friendly defaults. 6-digit tails such as 011603 naturally become
    # 01 / 16 / 03, but the chosen pattern is surfaced as an inference rather
    # than silently treated as ground truth.
    if len(digits) == 6:
        return digits[:2], digits[2:4], digits[4:6]
    if len(digits) == 5:
        return digits[:2], digits[2:4], digits[4:]
    if len(digits) == 4:
        return digits[:2], digits[2:3], digits[3:]
    if len(digits) >= 7:
        return digits[:2], digits[2:-2], digits[-2:]
    return None


def _infer_pattern(bin_names: Iterable[str]) -> dict[str, Any]:
    names=[str(x).strip() for x in bin_names if str(x).strip()]
    if not names:
        return {"pattern":"UNKNOWN","confidence":0.0,"sample":[],"digit_tail_length":None}
    shapes=[]; tail_lengths=[]; prefixes=[]
    for s in names:
        p,d,suffix=_split_alpha_numeric(s)
        prefixes.append(p)
        tail_lengths.append(len(d) if d else 0)
        shapes.append((p, len(d), suffix))
    common_shape, common_n = Counter(shapes).most_common(1)[0]
    prefix, digit_len, suffix = common_shape
    consistency = common_n / max(1,len(names))
    part = _partition_digits("0"*digit_len) if digit_len else None
    if part:
        widths=tuple(len(x) for x in part)
        token="".join([prefix or "", f"{{aisle:{widths[0]}}}", f"{{position:{widths[1]}}}", f"{{level:{widths[2]}}}", suffix or ""])
        base=.72 if digit_len in (5,6) else .58
        confidence=min(.97, base + .25*consistency)
    else:
        widths=None; token=f"{prefix or ''}{{unparsed:{digit_len}}}{suffix or ''}"; confidence=.25*consistency
    return {
        "pattern":token,
        "prefix":prefix,
        "suffix":suffix,
        "digit_tail_length":digit_len,
        "segment_widths":list(widths) if widths else None,
        "confidence":round(confidence,3),
        "shape_consistency":round(consistency,3),
        "sample":names[:8],
        "note":"Role labels are proposed and require visual/user validation before publish."
    }


def _zone_value(loc: dict[str, Any], strategy: str) -> str:
    strategy=str(strategy or "NONE").upper()
    zc=loc.get("zone_candidates") or {}
    if strategy == "EXPLICIT_ZONE":
        return str(loc.get("explicit_zone") or zc.get("EXPLICIT_ZONE") or "").strip()
    if strategy == "BIN_PREFIX":
        return str(loc.get("bin_prefix") or zc.get("BIN_PREFIX") or "").strip()
    if strategy == "STORAGE_SECTION":
        return str(loc.get("storage_section") or zc.get("STORAGE_SECTION") or "").strip()
    return ""


def _zone_candidates(locations: list[dict[str, Any]]) -> dict[str, Any]:
    total=max(1,len(locations))
    candidates=[]
    for strategy,label,key in [
        ("EXPLICIT_ZONE","WMS zone / area field","explicit_zone"),
        ("BIN_PREFIX","Bin prefix","bin_prefix"),
        ("STORAGE_SECTION","Storage section","storage_section"),
    ]:
        vals=[str(x.get(key) or "").strip() for x in locations]
        present=[v for v in vals if v]
        counts=Counter(present)
        coverage=len(present)/total
        cardinality=len(counts)
        useful=coverage >= 0.60 and 1 < cardinality <= 40
        score=(coverage * (1.0 if 1 < cardinality <= 20 else 0.7)) if useful else 0.0
        candidates.append({
            "strategy":strategy,"label":label,"coverage":round(coverage,3),
            "cardinality":cardinality,"values":[{"value":k,"count":v} for k,v in counts.most_common(50)],
            "useful":useful,"score":round(score,3),
        })
    useful=[c for c in candidates if c["useful"]]
    priority={"EXPLICIT_ZONE":3,"BIN_PREFIX":2,"STORAGE_SECTION":1}
    recommended=max(useful,key=lambda x:(x["score"],priority.get(x["strategy"],0)))["strategy"] if useful else "NONE"
    return {"recommended_strategy":recommended,"candidates":candidates,"zone_optional":True}


def build_layout_hierarchy(master: dict[str, Any], zone_strategy: str = "AUTO") -> dict[str, Any]:
    """Build both the legacy storage-type tree and an aisle-first zone domain.

    Aisle domains are authoritative for layout authoring. They preserve the exact
    distinct aisle values observed in each zone; no min..max expansion is used.
    Storage type is composition metadata inside an aisle, not an aisle selector.
    """
    zi=master.get("zone_inference") or {}
    strategy=str(zone_strategy or "AUTO").upper()
    if strategy == "AUTO":
        strategy=str(zi.get("recommended_strategy") or "NONE").upper()
    if strategy not in {"EXPLICIT_ZONE","BIN_PREFIX","STORAGE_SECTION","NONE"}:
        strategy="NONE"

    groups=defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    zone_aisles=defaultdict(lambda: defaultdict(list))
    for loc in master.get("locations",[]):
        zone=_zone_value(loc,strategy) if strategy != "NONE" else ""
        st=str(loc.get("storage_type") or "UNSPECIFIED")
        aisle=(loc.get("logical_structure") or {}).get("aisle")
        if aisle is None:
            continue
        aisle=int(aisle)
        groups[zone][st][aisle].append(loc)
        zone_aisles[zone][aisle].append(loc)

    zones=[]; leaves=[]
    for zone,stypes in sorted(groups.items(),key=lambda x:x[0]):
        znode={"zone":zone or "__NO_ZONE__","label":zone or "No zone","location_count":0,"storage_types":[]}
        for st,aisles in sorted(stypes.items(),key=lambda x:x[0]):
            snode={"storage_type":st,"location_count":0,"aisles":[]}
            for aisle,locs in sorted(aisles.items()):
                bays=sorted({(x.get("logical_structure") or {}).get("bay") for x in locs if (x.get("logical_structure") or {}).get("bay") is not None})
                levels=sorted({(x.get("logical_structure") or {}).get("level") for x in locs if (x.get("logical_structure") or {}).get("level") is not None})
                selector={"zone_strategy":strategy,"zone":zone,"storage_type":st,"aisle":aisle}
                leaf={"zone":zone,"storage_type":st,"aisle":aisle,"location_count":len(locs),"position_count":len(bays),"level_count":len(levels),"bay_values":bays,"level_values":levels,"positions":bays,"levels":levels,"selector":selector}
                snode["aisles"].append(leaf); snode["location_count"]+=len(locs); leaves.append(leaf)
            znode["storage_types"].append(snode); znode["location_count"]+=snode["location_count"]
        zones.append(znode)

    aisle_domains=[]
    for zone, aisles in sorted(zone_aisles.items(), key=lambda x:x[0]):
        aisle_rows=[]; zone_count=0
        for aisle, locs in sorted(aisles.items()):
            bays=sorted({int((x.get("logical_structure") or {}).get("bay")) for x in locs if (x.get("logical_structure") or {}).get("bay") is not None})
            levels=sorted({int((x.get("logical_structure") or {}).get("level")) for x in locs if (x.get("logical_structure") or {}).get("level") is not None})
            st_counts=Counter(str(x.get("storage_type") or "UNSPECIFIED") for x in locs)
            aisle_rows.append({
                "aisle":int(aisle),"location_count":len(locs),
                "position_count":len(bays),"level_count":len(levels),
                "bay_values":bays,"level_values":levels,
                "storage_types":[{"storage_type":k,"bin_count":v} for k,v in sorted(st_counts.items())],
                "selector":{"zone_strategy":strategy,"zone":zone,"aisle":int(aisle)},
            })
            zone_count += len(locs)
        vals=[x["aisle"] for x in aisle_rows]
        aisle_domains.append({
            "domain_id":f"{strategy}:{zone or '__NO_ZONE__'}",
            "zone":zone or "__NO_ZONE__","zone_value":zone,"label":zone or "No zone",
            "location_count":zone_count,"aisle_count":len(vals),"aisle_values":vals,
            "aisles":aisle_rows,
            "range_note":"Exact WMS aisle values only; gaps are preserved and no intermediate aisle IDs are invented.",
        })

    return {
        "zone_strategy":strategy,"zone_enabled":strategy != "NONE",
        "zones":zones,"flat_leaves":leaves,"aisle_domains":aisle_domains,
        "summary":{"zones":len(aisle_domains) if strategy != "NONE" else 0,
                   "storage_type_groups":sum(len(z["storage_types"]) for z in zones),
                   "aisle_groups":sum(len(d["aisles"]) for d in aisle_domains),
                   "locations":sum(d["location_count"] for d in aisle_domains)},
    }


def normalize_wms_rows(rows: Iterable[dict[str, Any]], source_system: str = "SAP") -> list[dict[str, Any]]:
    out=[]
    for i,row in enumerate(rows,1):
        bin_name=_pick(row,"LGPLA","storage bin","storage_bin","bin","bin name")
        if not bin_name:
            continue
        out.append({
            "source_row":i,
            "warehouse_number":_pick(row,"LGNUM","warehouse","warehouse number"),
            "storage_type":_pick(row,"LGTYP","storage type","storage_type"),
            "storage_section":_pick(row,"LGBER","storage section","storage_section"),
            "explicit_zone":_pick(row,"ZONE","zone","zone id","zone_id","area","area id","area_id","warehouse zone"),
            "bin_name":bin_name,
            "bin_prefix":_split_alpha_numeric(bin_name)[0],
            "explicit_aisle":_pick(row,"aisle","aisle id","aisle_id"),
            "explicit_bay":_pick(row,"bay","position","row","column"),
            "explicit_level":_pick(row,"level","tier"),
            "explicit_x":_pick(row,"x","x coordinate","x_coord","xcoord"),
            "explicit_y":_pick(row,"y","y coordinate","y_coord","ycoord"),
            "source_system":_pick(row,"source system",default=source_system) or source_system,
            "source_attributes":dict(row),
        })
    return out


def infer_spatial_master(rows: Iterable[dict[str, Any]], source_system: str = "SAP", role_overrides: dict[str, str] | None = None, zero_coordinate_policy: str = "AUTO") -> dict[str, Any]:
    locations=normalize_wms_rows(rows, source_system=source_system)
    zone_inference=_zone_candidates(locations)
    recommended_zone_strategy=zone_inference.get("recommended_strategy","NONE")
    # SAP WM commonly exports unmaintained LAGP coordinates as 0/0/0 rather
    # than blanks. AUTO treats an all-zero coordinate population as missing,
    # while preserving legitimate zero coordinates when non-zero geometry also
    # exists in the same extract.
    numeric_xy=[]
    for loc in locations:
        try:
            x=float(str(loc.get("explicit_x", "")).strip())
            y=float(str(loc.get("explicit_y", "")).strip())
            numeric_xy.append((x,y))
        except Exception:
            pass
    all_observed_xy_are_zero=bool(numeric_xy) and all(abs(x) < 1e-9 and abs(y) < 1e-9 for x,y in numeric_xy)
    zero_xy_is_missing = str(zero_coordinate_policy or "AUTO").upper() == "ZERO_IS_MISSING" or (
        str(zero_coordinate_policy or "AUTO").upper() == "AUTO" and all_observed_xy_are_zero
    )
    role_overrides=role_overrides or {}
    by_type=defaultdict(list)
    for loc in locations:
        by_type[(loc["warehouse_number"],loc["storage_type"])].append(loc)

    patterns=[]; structures=[]; mapped=[]; anomalies=[]
    for (warehouse,stype), group in sorted(by_type.items()):
        pat=_infer_pattern([x["bin_name"] for x in group])
        patterns.append({"warehouse_number":warehouse,"storage_type":stype,"count":len(group),**pat})
        widths=tuple(pat["segment_widths"]) if pat.get("segment_widths") else None
        parsed_group=[]
        for loc in group:
            prefix,digits,suffix=_split_alpha_numeric(loc["bin_name"])
            parts=_partition_digits(digits,widths) if widths else None
            aisle=_int_or_none(loc["explicit_aisle"])
            bay=_int_or_none(loc["explicit_bay"])
            level=_int_or_none(loc["explicit_level"])
            row_conf=.99 if aisle is not None else 0.0
            if parts:
                if aisle is None: aisle=int(parts[0]); row_conf=pat["confidence"]
                if bay is None: bay=int(parts[1])
                if level is None: level=int(parts[2])
            parse_ok=aisle is not None and bay is not None and level is not None
            if not parse_ok:
                anomalies.append({"bin_name":loc["bin_name"],"storage_type":stype,"reason":"Could not resolve aisle/position/level from available fields and dominant pattern"})
            # Do not invent physical X/Y. Preserve WMS values only when they are actually present.
            try:
                x=float(loc["explicit_x"]) if str(loc["explicit_x"]).strip() not in ("", "None") else None
            except Exception:
                x=None
            try:
                y=float(loc["explicit_y"]) if str(loc["explicit_y"]).strip() not in ("", "None") else None
            except Exception:
                y=None
            if zero_xy_is_missing and x is not None and y is not None and abs(x) < 1e-9 and abs(y) < 1e-9:
                x=y=None
            spatial_status="GEOMETRY_INFERRED" if x is not None and y is not None else ("STRUCTURE_INFERRED" if parse_ok else "UNMAPPED")
            confidence=round(min(1.0, row_conf if parse_ok else .0),3)
            rec={
                "location_id":f"{warehouse}:{stype}:{loc['bin_name']}" if warehouse or stype else loc["bin_name"],
                "warehouse_number":warehouse,"storage_type":stype,"storage_section":loc["storage_section"],
                "bin_name":loc["bin_name"],"source_system":loc["source_system"],
                "zone_candidates":{"EXPLICIT_ZONE":loc.get("explicit_zone") or None,"BIN_PREFIX":loc.get("bin_prefix") or None,"STORAGE_SECTION":loc.get("storage_section") or None},
                "logical_structure":{"zone":_zone_value(loc,recommended_zone_strategy) or None,"zone_strategy":recommended_zone_strategy,"aisle":aisle,"bay":bay,"level":level,"side":None},
                "physical_geometry":{"x":x,"y":y,"z":None},
                "operational_access":{"access_node_id":None,"travel_edge_id":None},
                "mapping":{"method":"WMS_INFERRED" if parse_ok else None,"confidence":confidence,"status":spatial_status,"pattern":pat["pattern"]},
                "source_row":loc["source_row"],
            }
            parsed_group.append(rec); mapped.append(rec)
        # Candidate rack structure = warehouse + storage type + aisle. Side remains
        # deliberately unresolved until the layout/numbering rule is validated.
        aisle_groups=defaultdict(list)
        for rec in parsed_group:
            a=rec["logical_structure"]["aisle"]
            if a is not None: aisle_groups[a].append(rec)
        for aisle,items in sorted(aisle_groups.items()):
            bays=sorted({r["logical_structure"]["bay"] for r in items if r["logical_structure"]["bay"] is not None})
            levels=sorted({r["logical_structure"]["level"] for r in items if r["logical_structure"]["level"] is not None})
            zone_values=sorted({str((r.get("logical_structure") or {}).get("zone") or "") for r in items})
            structures.append({
                "structure_id":f"ST:{warehouse or 'WH'}:{stype or 'NA'}:A{aisle:02d}",
                "warehouse_number":warehouse,"storage_type":stype,"aisle":aisle,"side":"UNRESOLVED",
                "zone":zone_values[0] if len(zone_values)==1 and zone_values[0] else None,"zone_strategy":recommended_zone_strategy,
                "location_count":len(items),"bay_values":bays,"level_values":levels,
                "bay_count":len(bays),"level_count":len(levels),
                "mapping_method":"PATTERN_MATCHED","confidence":pat["confidence"],"status":"STRUCTURE_INFERRED",
            })

    total=len(mapped); inferred=sum(1 for x in mapped if x["mapping"]["status"]!="UNMAPPED")
    xy=sum(1 for x in mapped if x["physical_geometry"]["x"] is not None and x["physical_geometry"]["y"] is not None)
    result={
        "schema":"warehouse-spatial-master-v1",
        "version":"0.1-draft",
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "source_system":source_system,
        "principles":[
            "WMS X/Y coordinates are optional enrichment, not a dependency",
            "logical WMS identity, physical geometry and operational access are separate",
            "AI/heuristic inferences must be validated before publish",
            "published mappings persist and are reused by inventory and workload data",
        ],
        "summary":{"locations":total,"structure_inferred":inferred,"with_wms_xy":xy,"candidate_structures":len(structures),"anomalies":len(anomalies),
                   "zero_xy_treated_as_missing":bool(zero_xy_is_missing),"observed_xy_pairs":len(numeric_xy)},
        "coordinate_policy":{"requested":str(zero_coordinate_policy or "AUTO").upper(),"zero_xy_is_missing":bool(zero_xy_is_missing),
                             "reason":"all observed X/Y pairs were 0/0" if all_observed_xy_are_zero else "mixed/non-zero coordinate population"},
        "pattern_candidates":patterns,
        "zone_inference":zone_inference,
        "storage_structures":structures,
        "locations":mapped,
        "anomalies":anomalies,
        "publish_status":"DRAFT_REVIEW_REQUIRED",
    }
    result["layout_hierarchy"]=build_layout_hierarchy(result,"AUTO")
    return result


def designer_mapping_rows(master: dict[str, Any]) -> list[dict[str, Any]]:
    rows=[]
    for loc in master.get("locations",[]):
        ls=loc.get("logical_structure") or {}
        if ls.get("aisle") is None or ls.get("bay") is None or ls.get("level") is None:
            continue
        st=loc.get("storage_type") or "NA"
        zone=str(ls.get("zone") or loc.get("bin_prefix") or ((loc.get("zone_candidates") or {}).get("BIN_PREFIX")) or "")
        side=str(ls.get("side") or "").upper()
        if side not in {"LEFT","RIGHT"}:
            try: side="LEFT" if int(ls.get("bay")) % 2 else "RIGHT"
            except Exception: side=""
        # Physical rack identity is aisle + side. Storage Type remains bin metadata only.
        rack=f"{zone or 'AISLE'}-A{int(ls['aisle']):02d}" + (f"-{side}" if side else "")
        rows.append({
            "rack":rack,"bay":int(ls["bay"]),"level":int(ls["level"]),"bin_name":loc.get("bin_name",""),
            "warehouse":loc.get("warehouse_number",""),"storage_type":st,"source_system":loc.get("source_system","SAP"),
            "confidence":(loc.get("mapping") or {}).get("confidence",0),"spatial_status":(loc.get("mapping") or {}).get("status","UNMAPPED"),
        })
    return rows


def mapping_csv_bytes(master: dict[str, Any]) -> bytes:
    fields=["rack","bay","level","bin_name","warehouse","storage_type","source_system","confidence","spatial_status"]
    buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=fields); w.writeheader(); w.writerows(designer_mapping_rows(master))
    return buf.getvalue().encode("utf-8")

# --- v51.2B.3 Rack / Storage Profiles ---------------------------------------
RACK_PROFILE_PRESETS = {
    "PALLET_RACK": {"label":"Pallet Rack","storage_kind":"RACK","rack_type":"PALLET","bay_pitch_ft":4.0,"rack_depth_ft":3.5,"level_height_ft":4.0,"aisle_width_ft":12.0,"access_sides":"BOTH","service_mode":"FORKLIFT"},
    "CARTON_SHELVING": {"label":"Carton / Shelving","storage_kind":"RACK","rack_type":"SHELVING","bay_pitch_ft":3.0,"rack_depth_ft":2.0,"level_height_ft":2.0,"aisle_width_ft":6.0,"access_sides":"BOTH","service_mode":"PICKER"},
    "REEL_RACK": {"label":"Reel Rack","storage_kind":"RACK","rack_type":"REEL","bay_pitch_ft":4.0,"rack_depth_ft":3.5,"level_height_ft":4.0,"aisle_width_ft":12.0,"access_sides":"BOTH","service_mode":"FORKLIFT"},
    "FLOOR_STORAGE": {"label":"Floor / Bulk Storage","storage_kind":"FLOOR","rack_type":"NONE","bay_pitch_ft":8.0,"rack_depth_ft":8.0,"level_height_ft":0.0,"aisle_width_ft":14.0,"access_sides":"OPEN","service_mode":"FORKLIFT"},
    "CUSTOM": {"label":"Custom","storage_kind":"RACK","rack_type":"CUSTOM","bay_pitch_ft":4.0,"rack_depth_ft":3.5,"level_height_ft":4.0,"aisle_width_ft":12.0,"access_sides":"BOTH","service_mode":"FORKLIFT"},
}


def storage_profile_key(selector: dict[str, Any]) -> str:
    strategy=str(selector.get("zone_strategy") or "NONE").upper()
    zone=str(selector.get("zone") or "")
    st=str(selector.get("storage_type") or "UNSPECIFIED")
    return f"{strategy}|{zone}|{st}"


def apply_storage_profile(master: dict[str, Any], selector: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Attach a reusable physical storage profile to one zone/storage-type group.

    The profile describes real storage characteristics. It deliberately does not
    assign image X/Y; drawing geometry remains a separate concern until mapping.
    """
    out=json.loads(json.dumps(master))
    key=storage_profile_key(selector)
    p=dict(profile or {})
    preset=str(p.get("preset") or "CUSTOM").upper()
    base=dict(RACK_PROFILE_PRESETS.get(preset, RACK_PROFILE_PRESETS["CUSTOM"]))
    base.update({k:v for k,v in p.items() if v is not None and v != ""})
    numeric=("bay_pitch_ft","rack_depth_ft","level_height_ft","aisle_width_ft")
    for k in numeric:
        try: base[k]=float(base.get(k,0) or 0)
        except Exception: base[k]=0.0
        if base[k] < 0: raise ValueError(f"{k} cannot be negative")
    base["preset"]=preset
    base["profile_key"]=key
    base["selector"]={"zone_strategy":str(selector.get("zone_strategy") or "NONE").upper(),"zone":str(selector.get("zone") or ""),"storage_type":str(selector.get("storage_type") or "")}
    base["updated_at"]=datetime.now(timezone.utc).isoformat()
    out.setdefault("storage_profiles",{})[key]=base
    return out


def get_storage_profile(master: dict[str, Any], selector: dict[str, Any]) -> dict[str, Any] | None:
    return (master.get("storage_profiles") or {}).get(storage_profile_key(selector))


# --- v51.2B.9.1 Physical Aisle / Rack Profiles -----------------------------
def aisle_profile_key(selector: dict[str, Any]) -> str:
    strategy=str(selector.get("zone_strategy") or "NONE").upper()
    zone=str(selector.get("zone") or "")
    aisle=selector.get("aisle")
    try:
        aisle=int(aisle)
    except Exception:
        raise ValueError("aisle is required for physical aisle profile")
    return f"{strategy}|{zone}|A{aisle:02d}"


def apply_aisle_profile(master: dict[str, Any], selector: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Attach physical dimensions/service attributes to one WMS aisle.

    Storage Type is deliberately NOT part of this key. Storage type remains a
    bin attribute/composition dimension and cannot create/split physical racks.
    """
    out=json.loads(json.dumps(master))
    key=aisle_profile_key(selector)
    p=dict(profile or {})
    preset=str(p.get("preset") or "CUSTOM").upper()
    base=dict(RACK_PROFILE_PRESETS.get(preset, RACK_PROFILE_PRESETS["CUSTOM"]))
    base.update({k:v for k,v in p.items() if v is not None and v != ""})
    for k in ("bay_pitch_ft","rack_depth_ft","level_height_ft","aisle_width_ft"):
        try: base[k]=float(base.get(k,0) or 0)
        except Exception: base[k]=0.0
        if base[k] < 0: raise ValueError(f"{k} cannot be negative")
    base["preset"]=preset
    base["profile_key"]=key
    base["selector"]={
        "zone_strategy":str(selector.get("zone_strategy") or "NONE").upper(),
        "zone":str(selector.get("zone") or ""),
        "aisle":int(selector.get("aisle")),
    }
    base["updated_at"]=datetime.now(timezone.utc).isoformat()
    out.setdefault("aisle_profiles",{})[key]=base
    return out


def get_aisle_profile(master: dict[str, Any], selector: dict[str, Any]) -> dict[str, Any] | None:
    try:
        key=aisle_profile_key(selector)
    except Exception:
        return None
    return (master.get("aisle_profiles") or {}).get(key)
