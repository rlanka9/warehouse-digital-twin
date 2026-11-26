from __future__ import annotations

from pathlib import Path
import argparse
import json
import math

import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()


def to_num(s):
    return pd.to_numeric(
        clean(s).str.replace(",", "", regex=False),
        errors="coerce",
    )


def to_date(s):
    return pd.to_datetime(s, errors="coerce")


def load_parquet(path: str) -> pd.DataFrame:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    return pd.read_parquet(p)


# ---------------------------------------------------------------------------
# Normalize inputs
# ---------------------------------------------------------------------------

def normalize_gr(gr: pd.DataFrame) -> pd.DataFrame:
    gr = gr.copy()

    for c in [
        "goods_movement_event_id","MBLNR","MJAHR","ZEILE",
        "MATNR","WERKS","LGORT","CHARG",
        "EBELN","EBELP","BWART","BUDAT","MEINS"
    ]:
        if c in gr.columns:
            gr[c] = clean(gr[c])

    if "quantity" in gr.columns:
        gr["_qty"] = pd.to_numeric(gr["quantity"], errors="coerce")
    elif "MENGE" in gr.columns:
        gr["_qty"] = to_num(gr["MENGE"])
    else:
        gr["_qty"] = math.nan

    gr["_date"] = (
        to_date(gr["BUDAT"])
        if "BUDAT" in gr.columns
        else pd.Series([pd.NaT] * len(gr), index=gr.index)
    )

    return gr


def normalize_inbound(inbound: pd.DataFrame):
    inbound = inbound.copy()

    for c in [
        "VBELN","POSNR","MATNR","WERKS","LGORT","CHARG",
        "VGBEL","VGBEL_REF","VGPOS","VGPOS_REF",
        "LFIMG","MEINS","WADAT","WADAT_IST"
    ]:
        if c in inbound.columns:
            inbound[c] = clean(inbound[c])

    inbound["_qty"] = (
        to_num(inbound["LFIMG"])
        if "LFIMG" in inbound.columns
        else pd.Series([math.nan] * len(inbound), index=inbound.index)
    )

    # Prefer planned GM date because WADAT_IST is sparse in this EL extract.
    date_source = None

    if "WADAT" in inbound.columns and (clean(inbound["WADAT"]) != "").any():
        date_source = "WADAT"
    elif "WADAT_IST" in inbound.columns and (clean(inbound["WADAT_IST"]) != "").any():
        date_source = "WADAT_IST"

    inbound["_date"] = (
        to_date(inbound[date_source])
        if date_source
        else pd.Series([pd.NaT] * len(inbound), index=inbound.index)
    )

    inbound["_po"] = ""
    inbound["_po_item"] = ""

    if "VGBEL" in inbound.columns and (clean(inbound["VGBEL"]) != "").any():
        inbound["_po"] = clean(inbound["VGBEL"])
    elif "VGBEL_REF" in inbound.columns:
        inbound["_po"] = clean(inbound["VGBEL_REF"])

    if "VGPOS" in inbound.columns and (clean(inbound["VGPOS"]) != "").any():
        inbound["_po_item"] = clean(inbound["VGPOS"])
    elif "VGPOS_REF" in inbound.columns:
        inbound["_po_item"] = clean(inbound["VGPOS_REF"])

    return inbound, date_source


def normalize_ltap(ltap: pd.DataFrame) -> pd.DataFrame:
    ltap = ltap.copy()

    for c in [
        "WENUM","WEPOS","TANUM","TAPOS","MATNR",
        "VLTYP","VLPLA","NLTYP","NLPLA",
        "VSOLM","NISTA","MEINS","QDATU","QZEIT",
        "WERKS","CHARG"
    ]:
        if c in ltap.columns:
            ltap[c] = clean(ltap[c])

    if "NISTA" in ltap.columns:
        ltap["_task_qty"] = to_num(ltap["NISTA"])
    elif "VSOLM" in ltap.columns:
        ltap["_task_qty"] = to_num(ltap["VSOLM"])
    else:
        ltap["_task_qty"] = math.nan

    return ltap


# ---------------------------------------------------------------------------
# Indexes
# ---------------------------------------------------------------------------

def build_ltap_indexes(ltap: pd.DataFrame):
    exact = {}
    by_doc = {}

    if ltap.empty or "WENUM" not in ltap.columns:
        return exact, by_doc

    doc = clean(ltap["WENUM"])

    item = (
        clean(ltap["WEPOS"])
        if "WEPOS" in ltap.columns
        else pd.Series([""] * len(ltap), index=ltap.index)
    )

    for idx in ltap.index:
        d = doc.loc[idx]
        i = item.loc[idx]

        if d:
            by_doc.setdefault(d, []).append(idx)

        if d and i:
            exact.setdefault(f"{d}|{i}", []).append(idx)

    return exact, by_doc


def build_inbound_indexes(inbound: pd.DataFrame):
    by_po_item = {}
    by_mat_batch = {}
    by_mat = {}

    for idx, row in inbound.iterrows():
        po = row.get("_po", "")
        poi = row.get("_po_item", "")
        mat = row.get("MATNR", "")
        batch = row.get("CHARG", "")

        if po and poi:
            by_po_item.setdefault(f"{po}|{poi}", []).append(idx)

        if mat and batch:
            by_mat_batch.setdefault(f"{mat}|{batch}", []).append(idx)

        if mat:
            by_mat.setdefault(mat, []).append(idx)

    return by_po_item, by_mat_batch, by_mat


# ---------------------------------------------------------------------------
# Derived physical matching
# ---------------------------------------------------------------------------

def physical_score(grow, irow, date_window_days):
    score = 0
    max_score = 0
    reasons = []

    max_score += 35
    if grow.get("MATNR","") and grow.get("MATNR","") == irow.get("MATNR",""):
        score += 35
        reasons.append("MATNR")

    if grow.get("CHARG","") and irow.get("CHARG",""):
        max_score += 25
        if grow["CHARG"] == irow["CHARG"]:
            score += 25
            reasons.append("CHARG")

    if grow.get("WERKS","") and irow.get("WERKS",""):
        max_score += 10
        if grow["WERKS"] == irow["WERKS"]:
            score += 10
            reasons.append("WERKS")

    if grow.get("LGORT","") and irow.get("LGORT",""):
        max_score += 10
        if grow["LGORT"] == irow["LGORT"]:
            score += 10
            reasons.append("LGORT")

    gq = grow.get("_qty", math.nan)
    iq = irow.get("_qty", math.nan)

    if pd.notna(gq) and pd.notna(iq):
        max_score += 10
        if abs(float(gq) - float(iq)) < 1e-9:
            score += 10
            reasons.append("QTY")

    gd = grow.get("_date", pd.NaT)
    idt = irow.get("_date", pd.NaT)

    if pd.notna(gd) and pd.notna(idt):
        max_score += 10
        delta = abs((gd - idt).days)
        if delta <= date_window_days:
            score += 10
            reasons.append(f"DATE<={date_window_days}D")

    return (
        round(score / max_score, 4) if max_score else 0.0,
        reasons,
    )


def resolve_inbound_for_gr(
    grow,
    inbound,
    by_po_item,
    by_mat_batch,
    by_mat,
    threshold,
    date_window_days,
):
    po = grow.get("EBELN","")
    poi = grow.get("EBELP","")
    mat = grow.get("MATNR","")
    batch = grow.get("CHARG","")

    # 1) Exact PO/item if inbound carries it
    po_key = f"{po}|{poi}" if po and poi else ""

    if po_key and po_key in by_po_item:
        matches = by_po_item[po_key]

        return {
            "method": "EXACT_PO_ITEM",
            "confidence": "EXACT" if len(matches) == 1 else "HIGH_AMBIGUOUS",
            "candidate_count": len(matches),
            "resolved_index": matches[0] if len(matches) == 1 else None,
            "score": 1.0,
            "reasons": ["EBELN","EBELP"],
        }

    # 2) Derived physical
    candidates = []

    if mat and batch and f"{mat}|{batch}" in by_mat_batch:
        candidates = by_mat_batch[f"{mat}|{batch}"]
    elif mat and mat in by_mat:
        candidates = by_mat[mat]

    scored = []

    for idx in candidates:
        score, reasons = physical_score(
            grow,
            inbound.loc[idx],
            date_window_days,
        )

        if score >= threshold:
            scored.append((score, idx, reasons))

    if not scored:
        return {
            "method": "",
            "confidence": "",
            "candidate_count": 0,
            "resolved_index": None,
            "score": 0.0,
            "reasons": [],
        }

    scored.sort(key=lambda x: x[0], reverse=True)
    top_score = scored[0][0]
    top = [x for x in scored if abs(x[0] - top_score) < 1e-9]

    if len(top) == 1:
        confidence = "HIGH" if top_score >= 0.95 else "MEDIUM"
        resolved_index = top[0][1]
    else:
        confidence = "AMBIGUOUS"
        resolved_index = None

    return {
        "method": "DERIVED_PHYSICAL_MATCH",
        "confidence": confidence,
        "candidate_count": len(top),
        "resolved_index": resolved_index,
        "score": top_score,
        "reasons": top[0][2],
    }


# ---------------------------------------------------------------------------
# GR -> LTAP bridge, preserving 1:N
# ---------------------------------------------------------------------------

def resolve_ltap_candidates(grow, exact_index, doc_index):
    mblnr = grow.get("MBLNR","")
    zeile = grow.get("ZEILE","")

    exact_key = f"{mblnr}|{zeile}" if mblnr and zeile else ""

    if exact_key and exact_key in exact_index:
        return "EXACT_DOCUMENT_ITEM", exact_index[exact_key]

    if mblnr and mblnr in doc_index:
        return "EXACT_DOCUMENT", doc_index[mblnr]

    return "", []


def main():
    p = argparse.ArgumentParser(
        description="Step 45B v2: Build auditable inbound -> GR -> LTAP linkages preserving 1:N warehouse tasks."
    )

    p.add_argument(
        "--gr-parquet",
        default=r"work\PA2\production\canonical\gr\goods_movement_events.parquet",
    )
    p.add_argument(
        "--inbound-parquet",
        default=r"work\PA2\production\staging\INBOUND_DELIVERY.parquet",
    )
    p.add_argument(
        "--ltap-parquet",
        default=r"work\PA2\production\staging\LTAP.parquet",
    )
    p.add_argument(
        "--output-dir",
        default=r"work\PA2\production\canonical\inbound_linkage_v2",
    )
    p.add_argument("--date-window-days", type=int, default=7)
    p.add_argument("--derived-threshold", type=float, default=0.80)

    args = p.parse_args()

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("Loading GR...", flush=True)
    gr = normalize_gr(load_parquet(args.gr_parquet))

    print("Loading inbound deliveries...", flush=True)
    inbound, inbound_date_field = normalize_inbound(
        load_parquet(args.inbound_parquet)
    )

    print("Loading LTAP...", flush=True)
    ltap = normalize_ltap(
        load_parquet(args.ltap_parquet)
    )

    ltap_exact, ltap_doc = build_ltap_indexes(ltap)
    by_po_item, by_mat_batch, by_mat = build_inbound_indexes(inbound)

    process_rows = []
    bridge_rows = []

    print(f"Processing {len(gr):,} GR events...", flush=True)

    for n, (_, grow) in enumerate(gr.iterrows(), start=1):
        gr_event_id = grow.get("goods_movement_event_id","")

        inbound_resolution = resolve_inbound_for_gr(
            grow,
            inbound,
            by_po_item,
            by_mat_batch,
            by_mat,
            args.derived_threshold,
            args.date_window_days,
        )

        inbound_row = None

        if inbound_resolution["resolved_index"] is not None:
            inbound_row = inbound.loc[inbound_resolution["resolved_index"]]

        ltap_method, ltap_candidates = resolve_ltap_candidates(
            grow,
            ltap_exact,
            ltap_doc,
        )

        # One process-level row per GR event
        process_rows.append({
            "goods_movement_event_id": gr_event_id,
            "gr_document": grow.get("MBLNR",""),
            "gr_item": grow.get("ZEILE",""),
            "gr_movement_type": grow.get("BWART",""),
            "gr_posting_date": grow.get("BUDAT",""),
            "material": grow.get("MATNR",""),
            "batch": grow.get("CHARG",""),
            "plant": grow.get("WERKS",""),
            "storage_location": grow.get("LGORT",""),
            "gr_quantity": grow.get("_qty", math.nan),
            "gr_uom": grow.get("MEINS",""),
            "purchase_order": grow.get("EBELN",""),
            "purchase_order_item": grow.get("EBELP",""),

            "inbound_delivery": (
                inbound_row.get("VBELN","")
                if inbound_row is not None
                else ""
            ),
            "inbound_item": (
                inbound_row.get("POSNR","")
                if inbound_row is not None
                else ""
            ),
            "inbound_link_method": inbound_resolution["method"],
            "inbound_link_confidence": inbound_resolution["confidence"],
            "inbound_candidate_count": inbound_resolution["candidate_count"],
            "derived_match_score": inbound_resolution["score"],
            "derived_match_reasons": ",".join(inbound_resolution["reasons"]),

            "ltap_link_method": ltap_method,
            "ltap_task_count": len(ltap_candidates),
            "has_ltap_match": len(ltap_candidates) > 0,
        })

        # 1:N bridge rows for every LTAP task
        for idx in ltap_candidates:
            trow = ltap.loc[idx]

            bridge_rows.append({
                "goods_movement_event_id": gr_event_id,
                "gr_document": grow.get("MBLNR",""),
                "gr_item": grow.get("ZEILE",""),
                "material": grow.get("MATNR",""),
                "batch": grow.get("CHARG",""),
                "gr_quantity": grow.get("_qty", math.nan),

                "transfer_order": trow.get("TANUM",""),
                "transfer_order_item": trow.get("TAPOS",""),
                "task_quantity": trow.get("_task_qty", math.nan),
                "task_uom": trow.get("MEINS",""),

                "source_storage_type": trow.get("VLTYP",""),
                "source_bin": trow.get("VLPLA",""),
                "destination_storage_type": trow.get("NLTYP",""),
                "destination_bin": trow.get("NLPLA",""),

                "ltap_match_method": ltap_method,
                "ltap_match_confidence": "EXACT",
            })

        if n % 2000 == 0:
            print(f"  processed {n:,}/{len(gr):,}", flush=True)

    process = pd.DataFrame(process_rows)
    bridge = pd.DataFrame(bridge_rows)

    process.to_parquet(
        out / "inbound_gr_process.parquet",
        index=False,
    )
    process.to_csv(
        out / "inbound_gr_process.csv",
        index=False,
    )

    bridge.to_parquet(
        out / "gr_to_warehouse_task_bridge.parquet",
        index=False,
    )
    bridge.to_csv(
        out / "gr_to_warehouse_task_bridge.csv",
        index=False,
    )

    # End-to-end expanded chain = process row joined to each LTAP bridge row.
    if not bridge.empty:
        end_to_end = bridge.merge(
            process[
                [
                    "goods_movement_event_id",
                    "inbound_delivery",
                    "inbound_item",
                    "inbound_link_method",
                    "inbound_link_confidence",
                    "purchase_order",
                    "purchase_order_item",
                    "gr_posting_date",
                    "plant",
                    "storage_location",
                ]
            ],
            on="goods_movement_event_id",
            how="left",
        )
    else:
        end_to_end = pd.DataFrame()

    end_to_end.to_parquet(
        out / "inbound_gr_putaway_chain.parquet",
        index=False,
    )

    end_to_end.to_csv(
        out / "inbound_gr_putaway_chain.csv",
        index=False,
    )

    # Exceptions
    exceptions = process[
        (process["inbound_delivery"] == "")
        | (~process["has_ltap_match"])
        | (process["inbound_link_confidence"].isin(
            ["AMBIGUOUS","HIGH_AMBIGUOUS"]
        ))
    ].copy()

    exceptions.to_csv(
        out / "inbound_linkage_exceptions.csv",
        index=False,
    )

    # Profiles
    inbound_quality = (
        process.groupby(
            ["inbound_link_method","inbound_link_confidence"],
            dropna=False,
        )
        .agg(
            gr_events=("goods_movement_event_id","count"),
            inbound_deliveries=("inbound_delivery","nunique"),
            materials=("material","nunique"),
        )
        .reset_index()
        .sort_values("gr_events", ascending=False)
    )

    inbound_quality.to_csv(
        out / "inbound_link_quality.csv",
        index=False,
    )

    ltap_profile = (
        process.groupby(
            ["ltap_link_method"],
            dropna=False,
        )
        .agg(
            gr_events=("goods_movement_event_id","count"),
            gr_events_with_tasks=("has_ltap_match","sum"),
            total_task_links=("ltap_task_count","sum"),
            max_tasks_per_gr=("ltap_task_count","max"),
        )
        .reset_index()
    )

    ltap_profile.to_csv(
        out / "ltap_link_quality.csv",
        index=False,
    )

    # Distribution of task fanout
    task_fanout = (
        process["ltap_task_count"]
        .value_counts()
        .sort_index()
        .rename_axis("ltap_task_count")
        .reset_index(name="gr_events")
    )

    task_fanout.to_csv(
        out / "gr_to_ltap_fanout.csv",
        index=False,
    )

    summary = {
        "warehouse": "PA2",
        "gr_events": len(process),
        "inbound_date_field_used": inbound_date_field,
        "linkage": {
            "gr_with_any_ltap_match": int(process["has_ltap_match"].sum()),
            "gr_without_ltap_match": int((~process["has_ltap_match"]).sum()),
            "total_gr_to_ltap_bridge_rows": len(bridge),
            "max_ltap_tasks_per_gr": int(process["ltap_task_count"].max()) if len(process) else 0,

            "gr_to_inbound_exact_po_item_rows": int(
                (process["inbound_link_method"] == "EXACT_PO_ITEM").sum()
            ),
            "gr_to_inbound_derived_rows": int(
                (process["inbound_link_method"] == "DERIVED_PHYSICAL_MATCH").sum()
            ),
            "gr_to_inbound_unique_rows": int(
                (process["inbound_delivery"] != "").sum()
            ),
            "unresolved_inbound_rows": int(
                (process["inbound_delivery"] == "").sum()
            ),

            "end_to_end_gr_events": int(
                (
                    (process["inbound_delivery"] != "")
                    & (process["has_ltap_match"])
                ).sum()
            ),
            "end_to_end_bridge_rows": len(
                end_to_end[
                    end_to_end["inbound_delivery"] != ""
                ]
            ) if not end_to_end.empty else 0,
        },
        "rules": {
            "gr_to_ltap": (
                "Preserve 1:N relationship. "
                "Exact GR MBLNR+ZEILE -> LTAP WENUM+WEPOS; "
                "fallback to exact document WENUM."
            ),
            "gr_to_inbound_exact": (
                "GR EBELN+EBELP -> inbound VGBEL/VGPOS only when populated."
            ),
            "gr_to_inbound_derived": (
                "MATNR + CHARG + WERKS + LGORT + quantity + date window."
            ),
            "derived_threshold": args.derived_threshold,
            "date_window_days": args.date_window_days,
            "inbound_date_preference": "WADAT first, WADAT_IST fallback",
        },
        "outputs": {
            "process": str(out / "inbound_gr_process.parquet"),
            "task_bridge": str(out / "gr_to_warehouse_task_bridge.parquet"),
            "end_to_end_chain": str(out / "inbound_gr_putaway_chain.parquet"),
            "exceptions": str(out / "inbound_linkage_exceptions.csv"),
            "inbound_quality": str(out / "inbound_link_quality.csv"),
            "ltap_quality": str(out / "ltap_link_quality.csv"),
            "fanout": str(out / "gr_to_ltap_fanout.csv"),
        },
    }

    (out / "inbound_linkage_v2_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\nSTEP 45B V2 COMPLETE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
