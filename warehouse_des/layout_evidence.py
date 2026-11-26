from __future__ import annotations

from io import BytesIO
from typing import Any, Iterable
import re


def _parse_aisle_token(text: str) -> int | None:
    s = str(text or '').strip().upper()
    # Accept common drawing labels such as 1, 01, A01, AISLE-01.
    m = re.fullmatch(r'(?:AISLE\s*[-:]?\s*|A)?0*(\d{1,3})', s)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None


def reconcile_layout_aisles(
    detections: Iterable[dict[str, Any]],
    wms_aisles: Iterable[int],
    zone: str | None = None,
) -> dict[str, Any]:
    """Compare drawing text evidence with WMS aisle IDs.

    Detection is evidence only: duplicates and unmatched drawing labels are retained
    for review instead of being silently resolved.
    """
    wanted = sorted({int(a) for a in wms_aisles if a is not None})
    by_aisle: dict[int, list[dict[str, Any]]] = {a: [] for a in wanted}
    extras: list[dict[str, Any]] = []
    for raw in detections:
        d = dict(raw)
        a = d.get('aisle')
        if a is None:
            a = _parse_aisle_token(d.get('text', ''))
        try:
            a = int(a) if a is not None else None
        except Exception:
            a = None
        if a in by_aisle:
            by_aisle[a].append(d)
        else:
            extras.append(d)

    rows = []
    for a in wanted:
        hits = sorted(by_aisle[a], key=lambda x: float(x.get('confidence', 0) or 0), reverse=True)
        best = hits[0] if hits else None
        rows.append({
            'wms_aisle': a,
            'drawing_match': bool(best),
            'candidate_count': len(hits),
            'best_candidate': best,
            'status': 'MATCHED' if len(hits) == 1 else ('AMBIGUOUS' if len(hits) > 1 else 'NOT_FOUND'),
        })
    return {
        'zone': zone or '',
        'wms_aisles': wanted,
        'matches': rows,
        'matched_count': sum(1 for x in rows if x['drawing_match']),
        'ambiguous_count': sum(1 for x in rows if x['status'] == 'AMBIGUOUS'),
        'not_found_count': sum(1 for x in rows if x['status'] == 'NOT_FOUND'),
        'unmatched_drawing_labels': extras,
        'note': 'Drawing labels are supporting evidence only; user confirmation is required before publish.',
    }


def analyze_layout_labels(image_bytes: bytes, min_confidence: float = 55.0, crop: dict[str, float] | None = None) -> dict[str, Any]:
    """Detect candidate aisle labels from a raw layout image.

    Uses local OCR only when available. Failure is non-fatal because manual label
    confirmation remains part of the UI workflow.
    """
    if not image_bytes:
        raise ValueError('No layout image bytes supplied')
    try:
        from PIL import Image
        import pytesseract
        from pytesseract import Output
    except Exception as exc:
        return {
            'engine': 'UNAVAILABLE', 'candidates': [],
            'message': 'Optional OCR backend is not installed. Use the printed aisle-sequence workflow or manual label confirmation; automatic OCR is not required.',
        }
    try:
        full_img = Image.open(BytesIO(image_bytes)).convert('RGB')
        ox = oy = 0
        img = full_img
        if crop:
            x1=max(0,int(min(float(crop.get('x1',0)),float(crop.get('x2',0)))))
            y1=max(0,int(min(float(crop.get('y1',0)),float(crop.get('y2',0)))))
            x2=min(full_img.width,int(max(float(crop.get('x1',full_img.width)),float(crop.get('x2',full_img.width)))))
            y2=min(full_img.height,int(max(float(crop.get('y1',full_img.height)),float(crop.get('y2',full_img.height)))))
            if x2>x1 and y2>y1:
                ox,oy=x1,y1
                img=full_img.crop((x1,y1,x2,y2))
        data = pytesseract.image_to_data(img, output_type=Output.DICT, config='--psm 11')
    except Exception as exc:
        return {
            'engine': 'UNAVAILABLE', 'candidates': [],
            'message': 'Optional OCR backend could not run. Use the printed aisle-sequence workflow or manual label confirmation.',
        }

    out = []
    n = len(data.get('text', []))
    for i in range(n):
        text = str(data['text'][i] or '').strip()
        aisle = _parse_aisle_token(text)
        if aisle is None:
            continue
        try:
            conf = float(data.get('conf', ['0'] * n)[i])
        except Exception:
            conf = 0.0
        if conf < float(min_confidence):
            continue
        x = int(data.get('left', [0] * n)[i]) + ox; y = int(data.get('top', [0] * n)[i]) + oy
        w = int(data.get('width', [0] * n)[i]); h = int(data.get('height', [0] * n)[i])
        if w <= 0 or h <= 0:
            continue
        out.append({
            'text': text, 'aisle': aisle, 'confidence': round(conf, 1),
            'bbox': {'x': x, 'y': y, 'w': w, 'h': h},
            'center': {'x': round(x + w / 2, 2), 'y': round(y + h / 2, 2)},
            'source': 'LAYOUT_TEXT_DETECTION', 'confirmed': False,
        })
    return {
        'engine': 'LOCAL_OCR', 'width': full_img.width, 'height': full_img.height, 'analysis_crop': crop,
        'candidates': out,
        'message': f'Detected {len(out)} numeric/alphanumeric aisle-label candidate(s). Confirm matches before using them.',
    }


def build_drawing_guided_aisle_plan(
    reconciliation: dict[str, Any],
    modules: Iterable[dict[str, Any]],
    region: dict[str, float] | None = None,
    line_margin_ratio: float = 0.08,
) -> dict[str, Any]:
    """Build suggested aisle order/orientation/centerlines from drawing-label evidence.

    Drawing evidence remains advisory. A suggested placement is only produced for
    WMS aisles with an unambiguous drawing label. If an analysis region is
    supplied, its bounds provide the service-aisle span; otherwise the label
    cloud provides only order/orientation and placement_status remains PARTIAL.
    """
    matches = list((reconciliation or {}).get("matches") or [])
    module_list = list(modules or [])
    by_primary = {int(m.get("primary_wms_aisle")): m for m in module_list if m.get("primary_wms_aisle") is not None}
    by_any: dict[int, dict[str, Any]] = {}
    for m in module_list:
        for a in m.get("wms_aisles") or []:
            try:
                by_any[int(a)] = m
            except Exception:
                pass

    points = []
    for row in matches:
        if row.get("status") != "MATCHED":
            continue
        cand = row.get("best_candidate") or {}
        c = cand.get("center") or {}
        try:
            x, y = float(c.get("x")), float(c.get("y"))
            aisle = int(row.get("wms_aisle"))
        except Exception:
            continue
        points.append({"wms_aisle": aisle, "x": x, "y": y, "candidate": cand})

    if len(points) >= 2:
        xs = [p["x"] for p in points]; ys = [p["y"] for p in points]
        x_span = max(xs) - min(xs); y_span = max(ys) - min(ys)
        # Labels spread horizontally => physical aisles are typically vertical.
        aisle_orientation = "VERTICAL" if x_span >= y_span else "HORIZONTAL"
        order_axis = "X" if aisle_orientation == "VERTICAL" else "Y"
        points.sort(key=lambda p: p["x"] if order_axis == "X" else p["y"])
    elif points:
        aisle_orientation = "UNKNOWN"
        order_axis = "UNKNOWN"
    else:
        aisle_orientation = "UNKNOWN"; order_axis = "UNKNOWN"

    drawing_order = [p["wms_aisle"] for p in points]
    numeric_direction = "UNKNOWN"
    if len(drawing_order) >= 2:
        if all(b > a for a, b in zip(drawing_order, drawing_order[1:])):
            numeric_direction = "ASCENDING"
        elif all(b < a for a, b in zip(drawing_order, drawing_order[1:])):
            numeric_direction = "DESCENDING"
        else:
            numeric_direction = "MIXED"

    rect = None
    if region:
        try:
            x1=min(float(region.get("x1")),float(region.get("x2"))); x2=max(float(region.get("x1")),float(region.get("x2")))
            y1=min(float(region.get("y1")),float(region.get("y2"))); y2=max(float(region.get("y1")),float(region.get("y2")))
            if x2 > x1 and y2 > y1:
                rect=(x1,y1,x2,y2)
        except Exception:
            rect=None

    suggestions=[]
    margin=max(0.0,min(float(line_margin_ratio),0.35))
    for p in points:
        m=by_primary.get(p["wms_aisle"]) or by_any.get(p["wms_aisle"])
        if not m:
            continue
        start=end=None
        if rect and aisle_orientation == "VERTICAL":
            x1,y1,x2,y2=rect; h=y2-y1
            start={"x":round(p["x"],3),"y":round(y1+h*margin,3)}
            end={"x":round(p["x"],3),"y":round(y2-h*margin,3)}
        elif rect and aisle_orientation == "HORIZONTAL":
            x1,y1,x2,y2=rect; w=x2-x1
            start={"x":round(x1+w*margin,3),"y":round(p["y"],3)}
            end={"x":round(x2-w*margin,3),"y":round(p["y"],3)}
        suggestions.append({
            "wms_aisle":p["wms_aisle"],
            "module_id":m.get("module_id"),
            "module_name":m.get("name"),
            "drawing_label":p["candidate"],
            "suggested_start":start,
            "suggested_end":end,
            "placement_status":"SUGGESTED" if start and end else "ORDER_ONLY",
            "requires_user_confirmation":True,
        })

    return {
        "zone":(reconciliation or {}).get("zone") or "",
        "aisle_orientation":aisle_orientation,
        "order_axis":order_axis,
        "drawing_order":drawing_order,
        "numeric_direction":numeric_direction,
        "matched_label_count":len(points),
        "analysis_region":region,
        "suggestions":suggestions,
        "note":"Suggested geometry is derived from confirmed drawing labels and the analysis region. It is advisory until the user accepts or adjusts it.",
    }
