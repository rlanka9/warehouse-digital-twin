from __future__ import annotations

from pathlib import Path
import argparse
import json
import math

import pandas as pd


def clean(s):
    return s.fillna("").astype(str).str.strip()


def num(s):
    return pd.to_numeric(
        clean(s).str.replace(",", "", regex=False),
        errors="coerce",
    )


def norm_date(s):
    return pd.to_datetime(s, errors="coerce")


def load_parquet(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    return pd.read_parquet(p)


def build_ltap_exact_index(ltap):
    if ltap.empty or "WENUM" not in ltap.columns:
        return {}, {}

    doc = clean(ltap["WENUM"])

    if "WEPOS" in ltap.columns:
        item = clean(ltap["WEPOS"])
    else:
        item = pd.Series([""] * len(ltap), index=ltap.index)

    exact = {}
    by_doc = {}

    for idx in ltap.index:
        d = doc.loc[idx]
        i = item.loc[idx]

        if d:
            by_doc.setdefault(d, []).append(idx)

        if d and i:
            exact.setdefault(f"{d}|{i}", []).append(idx)

    return exact, by_doc


def normalize_inbound(inbound):
    inbound = inbound.copy()

    for c in [
        "VBELN","POSNR","MATNR","WERKS","LGORT","CHARG",
        "VGBEL","VGBEL_REF","VGPOS","VGPOS_REF","LFIMG","MEINS","WADAT","WADAT_IST"
    ]:
        if c in inbound.columns:
            inbound[c] = clean(inbound[c])

    inbound["_qty"] = (
        num(inbound["LFIMG"])
        if "LFIMG" in inbound.columns
        else pd.Series([math.nan] * len(inbound), index=inbound.index)
    )

    date_source = None
    for c in ["WADAT_IST","WADAT"]:
        if c in inbound.columns and (clean(inbound[c]) != "").any():
            date_source = c
            break

    inbound["_date"] = (
        norm_date(inbound[date_source])
        if date_source
        else pd.Series([pd.NaT] * len(inbound), index=inbound.index)
    )

    inbound["_po"] = ""
    inbound["_po_item"] = ""

    # Use only fields that actually exist. We do not assume they are PO fields;
    # Step 45B records whether the values matched GR EBELN/EBELP.
    if "VGBEL" in inbound.columns:
        inbound["_po"] = clean(inbound["VGBEL"])
    elif "VGBEL_REF" in inbound.columns:
        inbound["_po"] = clean(inbound["VGBEL_REF"])

    if "VGPOS" in inbound.columns:
        inbound["_po_item"] = clean(inbound["VGPOS"])
    elif "VGPOS_REF" in inbound.columns:
        inbound["_po_item"] = clean(inbound["VGPOS_REF"])

    return inbound, date_source


def normalize_gr(gr):
    gr = gr.copy()

    for c in [
        "goods_movement_event_id","MBLNR","MJAHR","ZEILE","MATNR","WERKS","LGORT",
        "CHARG","EBELN","EBELP","BWART","BUDAT","VBELN_IM","MEINS"
    ]:
        if c in gr.columns:
            gr[c] = clean(gr[c])

    if "quantity" in gr.columns:
        gr["_qty"] = pd.to_numeric(gr["quantity"], errors="coerce")
    elif "MENGE" in gr.columns:
        gr["_qty"] = num(gr["MENGE"])
    else:
        gr["_qty"] = math.nan

    gr["_date"] = (
        norm_date(gr["BUDAT"])
        if "BUDAT" in gr.columns
        else pd.Series([pd.NaT] * len(gr), index=gr.index)
    )

    return gr


def physical_candidate_score(gr_row, in_row, date_window_days):
    score = 0
    max_score = 0
    reasons = []

    # Material: mandatory for a derived physical candidate.
    max_score += 35
    if gr_row.get("MATNR","") and gr_row.get("MATNR","") == in_row.get("MATNR",""):
        score += 35
        reasons.append("MATNR")

    # Batch is highly discriminating when populated.
    if gr_row.get("CHARG","") and in_row.get("CHARG",""):
        max_score += 25
        if gr_row["CHARG"] == in_row["CHARG"]:
            score += 25
            reasons.append("CHARG")

    if gr_row.get("WERKS","") and in_row.get("WERKS",""):
        max_score += 10
        if gr_row["WERKS"] == in_row["WERKS"]:
            score += 10
            reasons.append("WERKS")

    if gr_row.get("LGORT","") and in_row.get("LGORT",""):
        max_score += 10
        if gr_row["LGORT"] == in_row["LGORT"]:
            score += 10
            reasons.append("LGORT")

    gq = gr_row.get("_qty", math.nan)
    iq = in_row.get("_qty", math.nan)
    if pd.notna(gq) and pd.notna(iq):
        max_score += 10
        if abs(float(gq) - float(iq)) < 1e-9:
            score += 10
            reasons.append("QTY")

    gd = gr_row.get("_date", pd.NaT)
    idt = in_row.get("_date", pd.NaT)
    if pd.notna(gd) and pd.notna(idt):
        max_score += 10
        delta = abs((gd - idt).days)
        if delta <= date_window_days:
            score += 10
            reasons.append(f"DATE<= {date_window_days}d")

    normalized = round(score / max_score, 4) if max_score else 0.0
    return normalized, reasons


def build_inbound_indexes(inbound):
    by_po_item = {}
    by_material_batch = {}
    by_material = {}

    for idx, row in inbound.iterrows():
        po = row.get("_po","")
        poi = row.get("_po_item","")
        mat = row.get("MATNR","")
        batch = row.get("CHARG","")

        if po and poi:
            by_po_item.setdefault(f"{po}|{poi}", []).append(idx)

        if mat and batch:
            by_material_batch.setdefault(f"{mat}|{batch}", []).append(idx)

        if mat:
            by_material.setdefault(mat, []).append(idx)

    return by_po_item, by_material_batch, by_material


def confidence_for_exact_count(count):
    if count == 1:
        return "EXACT"
    if count > 1:
        return "HIGH_AMBIGUOUS"
    return ""


def main():
    p = argparse.ArgumentParser(
        description="Step 45B: Link PA2 inbound delivery -> GR -> LTAP using exact and derived evidence."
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
        default=r"work\PA2\production\canonical\inbound_linkage",
    )
    p.add_argument(
        "--date-window-days",
        type=int,
        default=7,
    )
    p.add_argument(
        "--derived-threshold",
        type=float,
        default=0.80,
    )
    args = p.parse_args()

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("Loading canonical GR...", flush=True)
    gr = normalize_gr(load_parquet(args.gr_parquet))

    print("Loading inbound deliveries...", flush=True)
    inbound_raw = load_parquet(args.inbound_parquet)
    inbound, inbound_date_field = normalize_inbound(inbound_raw)

    print("Loading LTAP...", flush=True)
    ltap = load_parquet(args.ltap_parquet)

    ltap_exact, ltap_doc = build_ltap_exact_index(ltap)
    inbound_po_item, inbound_mat_batch, inbound_mat = build_inbound_indexes(inbound)

    result_rows = []
    exact_po_count = 0
    exact_ltap_count = 0
    derived_count = 0
    unmatched_count = 0

    print(f"Linking {len(gr):,} GR events...", flush=True)

    for n, (_, grow) in enumerate(gr.iterrows(), start=1):
        event_id = grow.get("goods_movement_event_id","")
        mblnr = grow.get("MBLNR","")
        zeile = grow.get("ZEILE","")
        po = grow.get("EBELN","")
        poi = grow.get("EBELP","")
        mat = grow.get("MATNR","")
        batch = grow.get("CHARG","")

        # ------------------------------------------------------------
        # A) GR -> LTAP exact document/item
        # ------------------------------------------------------------
        ltap_method = ""
        ltap_confidence = ""
        ltap_matches = []

        exact_key = f"{mblnr}|{zeile}" if mblnr and zeile else ""

        if exact_key and exact_key in ltap_exact:
            ltap_matches = ltap_exact[exact_key]
            ltap_method = "EXACT_DOCUMENT_ITEM"
            ltap_confidence = confidence_for_exact_count(len(ltap_matches))
        elif mblnr and mblnr in ltap_doc:
            ltap_matches = ltap_doc[mblnr]
            ltap_method = "EXACT_DOCUMENT"
            ltap_confidence = confidence_for_exact_count(len(ltap_matches))

        if ltap_matches:
            exact_ltap_count += 1

        # Choose one LTAP representative only when unique.
        ltap_idx = ltap_matches[0] if len(ltap_matches) == 1 else None
        ltap_row = ltap.loc[ltap_idx] if ltap_idx is not None else None

        # ------------------------------------------------------------
        # B) GR -> Inbound Delivery via exact PO/item if available
        # ------------------------------------------------------------
        inbound_matches = []
        inbound_method = ""
        inbound_confidence = ""
        derived_score = 0.0
        derived_reasons = []

        poi_key = f"{po}|{poi}" if po and poi else ""

        if poi_key and poi_key in inbound_po_item:
            inbound_matches = inbound_po_item[poi_key]
            inbound_method = "EXACT_PO_ITEM"
            inbound_confidence = confidence_for_exact_count(len(inbound_matches))
            exact_po_count += 1

        # ------------------------------------------------------------
        # C) Derived physical match only if exact PO/item did not link
        # ------------------------------------------------------------
        if not inbound_matches:
            candidate_idxs = []

            if mat and batch and f"{mat}|{batch}" in inbound_mat_batch:
                candidate_idxs = inbound_mat_batch[f"{mat}|{batch}"]
            elif mat and mat in inbound_mat:
                candidate_idxs = inbound_mat[mat]

            scored = []

            for idx in candidate_idxs:
                score, reasons = physical_candidate_score(
                    grow,
                    inbound.loc[idx],
                    args.date_window_days,
                )

                if score >= args.derived_threshold:
                    scored.append((score, idx, reasons))

            scored.sort(key=lambda x: x[0], reverse=True)

            if scored:
                top_score = scored[0][0]
                top = [x for x in scored if abs(x[0] - top_score) < 1e-9]

                inbound_matches = [x[1] for x in top]
                derived_score = top_score
                derived_reasons = top[0][2]
                inbound_method = "DERIVED_PHYSICAL_MATCH"

                if len(top) == 1 and top_score >= 0.95:
                    inbound_confidence = "HIGH"
                elif len(top) == 1:
                    inbound_confidence = "MEDIUM"
                else:
                    inbound_confidence = "AMBIGUOUS"

                derived_count += 1

        if not inbound_matches:
            unmatched_count += 1

        inbound_idx = inbound_matches[0] if len(inbound_matches) == 1 else None
        inrow = inbound.loc[inbound_idx] if inbound_idx is not None else None

        result_rows.append({
            "goods_movement_event_id": event_id,
            "gr_document": mblnr,
            "gr_item": zeile,
            "gr_movement_type": grow.get("BWART",""),
            "gr_posting_date": grow.get("BUDAT",""),
            "material": mat,
            "batch": batch,
            "plant": grow.get("WERKS",""),
            "storage_location": grow.get("LGORT",""),
            "gr_quantity": grow.get("_qty", math.nan),
            "gr_uom": grow.get("MEINS",""),
            "purchase_order": po,
            "purchase_order_item": poi,

            "inbound_delivery": (
                inrow.get("VBELN","")
                if inrow is not None
                else ""
            ),
            "inbound_item": (
                inrow.get("POSNR","")
                if inrow is not None
                else ""
            ),
            "inbound_link_method": inbound_method,
            "inbound_link_confidence": inbound_confidence,
            "inbound_candidate_count": len(inbound_matches),
            "derived_match_score": derived_score,
            "derived_match_reasons": ",".join(derived_reasons),

            "transfer_order": (
                clean(pd.Series([ltap_row.get("TANUM","")])).iloc[0]
                if ltap_row is not None
                else ""
            ),
            "transfer_order_item": (
                clean(pd.Series([ltap_row.get("TAPOS","")])).iloc[0]
                if ltap_row is not None
                else ""
            ),
            "ltap_source_type": (
                clean(pd.Series([ltap_row.get("VLTYP","")])).iloc[0]
                if ltap_row is not None
                else ""
            ),
            "ltap_source_bin": (
                clean(pd.Series([ltap_row.get("VLPLA","")])).iloc[0]
                if ltap_row is not None
                else ""
            ),
            "ltap_destination_type": (
                clean(pd.Series([ltap_row.get("NLTYP","")])).iloc[0]
                if ltap_row is not None
                else ""
            ),
            "ltap_destination_bin": (
                clean(pd.Series([ltap_row.get("NLPLA","")])).iloc[0]
                if ltap_row is not None
                else ""
            ),
            "ltap_link_method": ltap_method,
            "ltap_link_confidence": ltap_confidence,
            "ltap_candidate_count": len(ltap_matches),
        })

        if n % 2000 == 0:
            print(f"  processed {n:,}/{len(gr):,}", flush=True)

    linked = pd.DataFrame(result_rows)

    linked.to_parquet(
        out / "inbound_process_linkage.parquet",
        index=False,
    )
    linked.to_csv(
        out / "inbound_process_linkage.csv",
        index=False,
    )

    # ------------------------------------------------------------
    # Profiles
    # ------------------------------------------------------------
    inbound_quality = (
        linked.groupby(
            ["inbound_link_method", "inbound_link_confidence"],
            dropna=False,
        )
        .agg(
            rows=("goods_movement_event_id", "count"),
            inbound_deliveries=("inbound_delivery", "nunique"),
            materials=("material", "nunique"),
        )
        .reset_index()
        .sort_values("rows", ascending=False)
    )

    inbound_quality.to_csv(
        out / "inbound_link_quality.csv",
        index=False,
    )

    ltap_quality = (
        linked.groupby(
            ["ltap_link_method", "ltap_link_confidence"],
            dropna=False,
        )
        .agg(
            rows=("goods_movement_event_id", "count"),
            transfer_orders=("transfer_order", "nunique"),
            materials=("material", "nunique"),
        )
        .reset_index()
        .sort_values("rows", ascending=False)
    )

    ltap_quality.to_csv(
        out / "ltap_link_quality.csv",
        index=False,
    )

    # End-to-end only where both inbound and LTAP are uniquely resolved.
    end_to_end = linked[
        (linked["inbound_delivery"] != "")
        & (linked["transfer_order"] != "")
    ].copy()

    end_to_end.to_parquet(
        out / "inbound_gr_putaway_chain.parquet",
        index=False,
    )

    end_to_end.to_csv(
        out / "inbound_gr_putaway_chain.csv",
        index=False,
    )

    exception = linked[
        (linked["inbound_delivery"] == "")
        | (linked["transfer_order"] == "")
        | (linked["inbound_link_confidence"].isin(["AMBIGUOUS","HIGH_AMBIGUOUS"]))
        | (linked["ltap_link_confidence"].isin(["HIGH_AMBIGUOUS"]))
    ].copy()

    exception.to_csv(
        out / "inbound_linkage_exceptions.csv",
        index=False,
    )

    summary = {
        "warehouse": "PA2",
        "gr_events": len(linked),
        "inbound_date_field_used": inbound_date_field,
        "linkage": {
            "gr_to_ltap_rows_with_any_match": int(
                (linked["ltap_candidate_count"] > 0).sum()
            ),
            "gr_to_ltap_unique_rows": int(
                (linked["transfer_order"] != "").sum()
            ),
            "gr_to_inbound_exact_po_item_rows": int(
                (linked["inbound_link_method"] == "EXACT_PO_ITEM").sum()
            ),
            "gr_to_inbound_derived_rows": int(
                (linked["inbound_link_method"] == "DERIVED_PHYSICAL_MATCH").sum()
            ),
            "gr_to_inbound_unique_rows": int(
                (linked["inbound_delivery"] != "").sum()
            ),
            "end_to_end_unique_rows": len(end_to_end),
            "unresolved_inbound_rows": int(
                (linked["inbound_delivery"] == "").sum()
            ),
            "unresolved_ltap_rows": int(
                (linked["transfer_order"] == "").sum()
            ),
        },
        "rules": {
            "exact_document": "GR MBLNR+ZEILE -> LTAP WENUM+WEPOS",
            "exact_po_item": "GR EBELN+EBELP -> inbound VGBEL/VGPOS when populated",
            "derived_physical_match": (
                "MATNR + CHARG + WERKS + LGORT + quantity + date-window"
            ),
            "derived_threshold": args.derived_threshold,
            "date_window_days": args.date_window_days,
        },
        "outputs": {
            "linkage": str(out / "inbound_process_linkage.parquet"),
            "end_to_end_chain": str(out / "inbound_gr_putaway_chain.parquet"),
            "exceptions": str(out / "inbound_linkage_exceptions.csv"),
            "inbound_quality": str(out / "inbound_link_quality.csv"),
            "ltap_quality": str(out / "ltap_link_quality.csv"),
        },
    }

    (out / "inbound_linkage_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\nSTEP 45B COMPLETE")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
