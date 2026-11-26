from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from statistics import median
from typing import Any
import re


def _split_core(bin_name: str) -> tuple[str, str, str]:
    s=str(bin_name or '').strip()
    m=re.match(r'^([^0-9]*)([0-9]+)(.*)$', s)
    if not m:
        return s,'',''
    return m.group(1),m.group(2),m.group(3)


def _side_from_parity(value: int | None, rule: dict[str, Any]) -> str | None:
    if value is None or not rule or not rule.get('enabled'):
        return None
    odd=str(rule.get('odd') or 'LEFT').upper()
    even=str(rule.get('even') or 'RIGHT').upper()
    return odd if int(value)%2 else even


def _parse_user_rule_hints(text: str) -> dict[str, Any]:
    t=str(text or '').lower()
    hints={}
    # Match the relationship locally so a sentence like
    # "odd positions are left and even positions are right" is not confused
    # merely because both left/right words occur in the full text.
    for parity in ('odd','even'):
        m=re.search(rf'\b{parity}\b(?:\s+\w+){{0,5}}?\s*(?:=|are|is|to|on)?\s*\b(left|right)\b', t)
        if m:
            hints[parity]=m.group(1).upper()
    return hints


def _exception_candidates(master: dict[str, Any]) -> list[dict[str, Any]]:
    """Surface unusual aisle/location groups; never silently classify them as physical aisles."""
    out=[]
    by_zone=defaultdict(lambda: defaultdict(list))
    for loc in master.get('locations',[]):
        ls=loc.get('logical_structure') or {}
        zone=str(ls.get('zone') or '')
        aisle=ls.get('aisle')
        if aisle is not None:
            by_zone[zone][int(aisle)].append(loc)
    for zone, amap in sorted(by_zone.items()):
        vals=sorted(amap)
        if len(vals) < 3:
            continue
        gaps=[b-a for a,b in zip(vals,vals[1:]) if b>a]
        typical=median(gaps) if gaps else 1
        # candidate if isolated far from the main sequence. This catches things
        # like 01..13 + 99 without hard-coding any customer's aisle number.
        for i,a in enumerate(vals):
            nearest=min([abs(a-b) for b in vals if b!=a], default=0)
            if nearest > max(5, typical*4):
                out.append({
                    'exception_id':f'AISLE:{zone or "NOZONE"}:{a:02d}',
                    'kind':'AISLE_OUTLIER','zone':zone or None,'aisle':a,
                    'location_count':len(amap[a]),
                    'reason':f'Aisle {a:02d} is isolated from the other aisle values in this zone.',
                    'recommended_action':'USER_CLASSIFY_AND_PLACE',
                    'classification':None,'physical_behavior':'USER_PLACE','status':'REVIEW_REQUIRED',
                })
    for a in master.get('anomalies',[]):
        out.append({
            'exception_id':f'LOCATION:{a.get("bin_name")}',
            'kind':'UNPARSED_LOCATION','bin_name':a.get('bin_name'),
            'storage_type':a.get('storage_type'),'location_count':1,
            'reason':a.get('reason') or 'Location does not match the dominant spatial grammar.',
            'recommended_action':'USER_CLASSIFY_AND_PLACE_OR_LOGICAL_ONLY',
            'classification':None,'physical_behavior':'USER_PLACE','status':'REVIEW_REQUIRED',
        })
    # dedupe while preserving order
    seen=set(); dedup=[]
    for x in out:
        if x['exception_id'] in seen: continue
        seen.add(x['exception_id']); dedup.append(x)
    return dedup


def propose_spatial_rule_profile(master: dict[str, Any], user_rules: str = '', profile_name: str = '') -> dict[str, Any]:
    """Propose a reusable company/warehouse spatial rule profile.

    AI can use the returned prompt_context, but deterministic code uses the
    structured fields below after user confirmation.
    """
    locs=master.get('locations') or []
    bins=[str(x.get('bin_name') or '') for x in locs if x.get('bin_name')]
    shape_counts=Counter()
    prefixes=Counter()
    suffixes=Counter()
    for b in bins:
        p,d,s=_split_core(b)
        shape_counts[(len(p),len(d),len(s))]+=1
        if p: prefixes[p]+=1
        if s: suffixes[s]+=1
    common_shape, common_count = shape_counts.most_common(1)[0] if shape_counts else ((0,0,0),0)
    p_len,d_len,s_len=common_shape
    consistency=common_count/max(1,len(bins))
    # Prefer the dominant inferred pattern widths already produced by the digest.
    widths=[]
    candidates=master.get('pattern_candidates') or []
    width_votes=Counter(tuple(x.get('segment_widths') or []) for x in candidates if x.get('segment_widths'))
    if width_votes:
        widths=list(width_votes.most_common(1)[0][0])
    elif d_len==6:
        widths=[2,2,2]
    user_hints=_parse_user_rule_hints(user_rules)
    parity_rule={
        'enabled':bool(user_hints), 'field':'position',
        'odd':user_hints.get('odd','LEFT'), 'even':user_hints.get('even','RIGHT'),
        'source':'USER_RULE' if user_hints else 'UNCONFIRMED',
    }
    zone_strategy=(master.get('zone_inference') or {}).get('recommended_strategy','NONE')
    profile={
        'schema':'warehouse-spatial-rule-profile-v1',
        'profile_id':re.sub(r'[^A-Za-z0-9_-]+','_', profile_name.strip() or 'DRAFT_SPATIAL_RULE_PROFILE'),
        'name':profile_name.strip() or 'Draft Spatial Rule Profile',
        'status':'PROPOSED_REVIEW_REQUIRED',
        'created_at':datetime.now(timezone.utc).isoformat(),
        'source_system':master.get('source_system'),
        'natural_language_rules':str(user_rules or '').strip(),
        'location_grammar':{
            'strategy':'FIXED_WIDTH_WITH_OPTIONAL_SUFFIX' if widths else 'INFERRED',
            'zone':{'source':'BIN_PREFIX','width':p_len if p_len else 1,'optional':zone_strategy=='NONE'},
            'aisle':{'width':widths[0] if len(widths)>0 else None},
            'position':{'width':widths[1] if len(widths)>1 else None},
            'level':{'width':widths[2] if len(widths)>2 else None},
            'suffix':{'optional':True,'observed_values':[k for k,_ in suffixes.most_common(20)]},
            'shape_consistency':round(consistency,3),
        },
        'zone_rule':{'strategy':zone_strategy,'source':'WMS_DIGEST'},
        'side_rule':parity_rule,
        'drawing_rule':{
            'aisle_labels_are_evidence':True,
            'zone_scoped':True,
            'require_user_confirmation':True,
            'ocr_optional':True,
        },
        'generation_policy':{
            'auto_build_standard_locations':True,
            'surface_exceptions_only':True,
            'do_not_invent_missing_aisles':True,
            'do_not_invent_xy':True,
        },
        'exceptions':_exception_candidates(master),
        'evidence':{
            'location_count':len(locs),
            'dominant_prefixes':[{'value':k,'count':v} for k,v in prefixes.most_common(20)],
            'dominant_shape':{'prefix_width':p_len,'digit_width':d_len,'suffix_width':s_len,'coverage':round(consistency,3)},
        },
    }
    profile['prompt_context']=build_rule_prompt_context(profile)
    return profile


def build_rule_prompt_context(profile: dict[str, Any]) -> str:
    g=profile.get('location_grammar') or {}
    sr=profile.get('side_rule') or {}
    zr=profile.get('zone_rule') or {}
    ex=profile.get('exceptions') or []
    lines=[
        'Warehouse Spatial Rule Profile',
        f"Profile: {profile.get('name')}",
        f"Location grammar: {g.get('strategy')}",
        f"Zone source: {(g.get('zone') or {}).get('source')} / strategy {zr.get('strategy')}",
        f"Aisle width: {(g.get('aisle') or {}).get('width')}; position width: {(g.get('position') or {}).get('width')}; level width: {(g.get('level') or {}).get('width')}",
    ]
    if sr.get('enabled'):
        lines.append(f"Rack-side rule: odd {sr.get('field')} = {sr.get('odd')}; even {sr.get('field')} = {sr.get('even')}.")
    if profile.get('natural_language_rules'):
        lines.append('User-confirmed/entered rules: '+profile['natural_language_rules'])
    if ex:
        lines.append('Exceptions requiring review: '+', '.join(str(x.get('exception_id')) for x in ex[:30]))
    lines.append('Use these rules to interpret warehouse locations and drawing evidence. Do not invent missing aisle IDs, physical coordinates, or exception semantics. Ask for user confirmation when evidence conflicts.')
    return '\n'.join(lines)


def apply_spatial_rule_profile(master: dict[str, Any], profile: dict[str, Any], confirmed: bool = False) -> dict[str, Any]:
    """Apply confirmed structured rules deterministically to all locations."""
    from warehouse_des.spatial_master import build_layout_hierarchy
    out=deepcopy(master)
    g=profile.get('location_grammar') or {}
    widths=[(g.get(k) or {}).get('width') for k in ('aisle','position','level')]
    if not all(isinstance(x,int) and x>0 for x in widths):
        raise ValueError('Rule profile needs positive fixed widths for aisle, position and level before deterministic application.')
    zone_cfg=g.get('zone') or {}
    side_rule=profile.get('side_rule') or {}
    exceptions={str(x.get('exception_id')):x for x in profile.get('exceptions') or []}
    applied=0; failed=[]
    for loc in out.get('locations',[]):
        b=str(loc.get('bin_name') or '')
        prefix,digits,suffix=_split_core(b)
        need=sum(widths)
        if len(digits) < need:
            failed.append(b); continue
        core=digits[:need]
        try:
            aisle=int(core[:widths[0]])
            pos=int(core[widths[0]:widths[0]+widths[1]])
            level=int(core[widths[0]+widths[1]:])
        except Exception:
            failed.append(b); continue
        zone=prefix if str(zone_cfg.get('source') or '').upper()=='BIN_PREFIX' else (loc.get('logical_structure') or {}).get('zone')
        ls=loc.setdefault('logical_structure',{})
        ls.update({'zone':zone or None,'aisle':aisle,'bay':pos,'level':level,'side':_side_from_parity(pos,side_rule),'suffix':suffix or None})
        loc.setdefault('mapping',{}).update({
            'method':'RULE_PROFILE','confidence':1.0 if confirmed else .95,
            'status':'STRUCTURE_INFERRED','rule_profile_id':profile.get('profile_id'),
        })
        applied+=1
    p=deepcopy(profile)
    p['status']='CONFIRMED' if confirmed else 'APPLIED_UNCONFIRMED'
    p['applied_at']=datetime.now(timezone.utc).isoformat()
    out['spatial_rule_profile']=p
    out['rule_application_summary']={'applied':applied,'failed':len(failed),'failed_bins':failed[:100]}
    out['layout_hierarchy']=build_layout_hierarchy(out, (p.get('zone_rule') or {}).get('strategy') or 'AUTO')
    out['publish_status']='DRAFT_REVIEW_REQUIRED'
    return out


def classify_spatial_exception(profile: dict[str, Any], exception_id: str, classification: str, physical_behavior: str = 'USER_PLACE', notes: str = '') -> dict[str, Any]:
    out=deepcopy(profile)
    found=False
    for ex in out.get('exceptions') or []:
        if str(ex.get('exception_id'))==str(exception_id):
            ex['classification']=str(classification or '').strip() or None
            ex['physical_behavior']=str(physical_behavior or 'USER_PLACE').upper()
            ex['notes']=str(notes or '').strip()
            ex['status']='USER_CONFIRMED'
            found=True
            break
    if not found:
        raise ValueError(f'Exception not found: {exception_id}')
    out['prompt_context']=build_rule_prompt_context(out)
    return out
