from __future__ import annotations

from pathlib import Path
import json
import pandas as pd
import streamlit as st

from padc_app.dashboard.te_fiori_theme import page_title


# Canonical objects deliberately use WMS-neutral names. Paths are resolved
# relative to work/<warehouse>/production and the historical dataset root.
CANONICAL_OBJECTS = [
    {
        "domain": "Inventory",
        "object": "InventorySegment",
        "grain": "One current inventory segment / SAP WM quant",
        "key": "inventory_segment_id",
        "source": "LQUA + MaterialProfile + BatchProfile",
        "relative": "canonical/inventory/inventory_segment.parquet",
    },
    {
        "domain": "Master Data",
        "object": "MaterialProfile",
        "grain": "One material",
        "key": "material_id",
        "source": "MARA + MARM + MLGN",
        "relative": "canonical/inventory/material_profile.parquet",
    },
    {
        "domain": "Master Data",
        "object": "BatchProfile",
        "grain": "One material + batch",
        "key": "material_id + batch_id",
        "source": "MCHA + MCH1, scoped to current PA2 inventory",
        "relative": "canonical/inventory/batch_profile.parquet",
    },
    {
        "domain": "Constraints",
        "object": "MaterialStorageConstraint",
        "grain": "One material + storage type rule",
        "key": "material_id + storage_type",
        "source": "MLGT",
        "relative": "canonical/inventory/material_storage_constraints.parquet",
    },
    {
        "domain": "Constraints",
        "object": "StorageTypeConstraint",
        "grain": "One warehouse + storage type",
        "key": "warehouse_id + storage_type",
        "source": "T301",
        "relative": "canonical/inventory/storage_type_constraints.parquet",
    },
    {
        "domain": "Optimization",
        "object": "SlottingConstraintBase",
        "grain": "One current inventory segment prepared for constraint evaluation",
        "key": "inventory_segment_id",
        "source": "Canonical inventory + material/storage constraints",
        "relative": "canonical/inventory/slotting_constraint_base.parquet",
    },
    {
        "domain": "Inventory Events",
        "object": "GoodsMovementEvent",
        "grain": "One material-document item",
        "key": "goods_movement_event_id",
        "source": "MKPF/MSEG GR canonicalization",
        "relative": "canonical/gr/goods_movement_events.parquet",
    },
    {
        "domain": "Inbound Process",
        "object": "InboundGRProcess",
        "grain": "One goods-receipt event with inbound linkage evidence",
        "key": "goods_movement_event_id",
        "source": "Inbound Delivery + GR + canonical matching",
        "relative": "canonical/inbound_linkage_v2/inbound_gr_process.parquet",
    },
    {
        "domain": "Inbound Process",
        "object": "GRWarehouseTaskBridge",
        "grain": "One GR event → one warehouse task relationship",
        "key": "goods_movement_event_id + transfer_order + transfer_order_item",
        "source": "GR MBLNR/ZEILE ↔ LTAP WENUM/WEPOS",
        "relative": "canonical/inbound_linkage_v2/gr_to_warehouse_task_bridge.parquet",
    },
    {
        "domain": "Inbound Process",
        "object": "InboundGRPutawayChain",
        "grain": "Expanded inbound → GR → putaway task chain",
        "key": "goods_movement_event_id + transfer_order + transfer_order_item",
        "source": "Canonical process + GR/task bridge",
        "relative": "canonical/inbound_linkage_v2/inbound_gr_putaway_chain.parquet",
    },
    {
        "domain": "Slotting",
        "object": "RotationPolicy",
        "grain": "One current inventory segment",
        "key": "inventory_segment_id",
        "source": "Canonical inventory FIFO/FEFO classification",
        "relative": "results/constraint_slotting/rotation_policy.parquet",
    },
    {
        "domain": "Slotting",
        "object": "CurrentInventoryConstraintAssessment",
        "grain": "One current inventory segment",
        "key": "inventory_segment_id",
        "source": "Canonical constraint engine",
        "relative": "results/constraint_slotting/current_inventory_constraint_assessment.parquet",
    },
    {
        "domain": "Slotting",
        "object": "UnifiedSlottingRanking",
        "grain": "One strategic material/source/target opportunity",
        "key": "material_id + source_bin + target_bin",
        "source": "Historical opportunity + canonical constraints + execution readiness",
        "relative": "results/unified_slotting_v2/unified_slotting_ranking.parquet",
    },
]


@st.cache_data(show_spinner=False)
def _read_parquet(path: str) -> pd.DataFrame:
    return pd.read_parquet(path)


def _production_root(dataset_root: Path) -> Path:
    # Historical root normally = work/PA2/20260101_20260801.
    # Canonical production root = work/PA2/production.
    if dataset_root.name.lower() == "production":
        return dataset_root
    return dataset_root.parent / "production"


def _catalog(dataset_root: Path) -> pd.DataFrame:
    prod = _production_root(dataset_root)
    rows = []
    for obj in CANONICAL_OBJECTS:
        path = prod / obj["relative"]
        rows.append({
            **obj,
            "status": "Available" if path.exists() else "Not built",
            "path": str(path),
        })
    return pd.DataFrame(rows)


def _schema_profile(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    total = len(df)
    for c in df.columns:
        s = df[c]
        populated = int(s.notna().sum())
        # Blank strings are also treated as not populated for display/profile purposes.
        if s.dtype == "object":
            populated = int((s.fillna("").astype(str).str.strip() != "").sum())
        try:
            distinct = int(s.nunique(dropna=True))
        except Exception:
            distinct = 0
        sample = ""
        try:
            z = s.dropna()
            if s.dtype == "object":
                z = z[z.astype(str).str.strip() != ""]
            sample = " | ".join(z.astype(str).drop_duplicates().head(3).tolist())
        except Exception:
            pass
        rows.append({
            "Column": c,
            "Data Type": str(s.dtype),
            "Populated": populated,
            "Population %": round(populated / total * 100, 2) if total else 0.0,
            "Distinct": distinct,
            "Sample Values": sample,
        })
    return pd.DataFrame(rows)


def _apply_filters(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    f = df.copy()

    likely = [
        c for c in [
            "material_id", "batch_id", "warehouse_id", "plant",
            "storage_type", "storage_bin", "storage_location",
            "event_type", "gr_movement_type", "purchase_order",
            "inbound_delivery", "transfer_order", "rotation_class",
            "recommendation_status", "execution_status",
        ] if c in f.columns
    ]

    if likely:
        chosen = st.multiselect(
            "Quick filter fields",
            likely,
            default=[],
            key=f"{prefix}_quick_fields",
            help="Choose one or more canonical fields to expose as exact-value filters.",
        )

        cols = st.columns(min(3, max(1, len(chosen))))
        for i, c in enumerate(chosen):
            vals = (
                f[c].fillna("").astype(str).str.strip()
                .loc[lambda x: x != ""]
                .drop_duplicates()
                .sort_values()
            )
            # Protect the UI from very high-cardinality dropdowns.
            if len(vals) <= 500:
                selected = cols[i % len(cols)].multiselect(
                    c,
                    vals.tolist(),
                    key=f"{prefix}_{c}",
                )
                if selected:
                    f = f[f[c].fillna("").astype(str).str.strip().isin(selected)]
            else:
                text = cols[i % len(cols)].text_input(
                    f"{c} contains",
                    key=f"{prefix}_{c}_contains",
                )
                if text:
                    f = f[
                        f[c].fillna("").astype(str)
                        .str.contains(text, case=False, regex=False)
                    ]

    query = st.text_input(
        "Search displayed data",
        placeholder="Material, batch, bin, PO, delivery, task…",
        key=f"{prefix}_search",
    )
    if query:
        text_cols = [
            c for c in f.columns
            if f[c].dtype == "object" or str(f[c].dtype).startswith("string")
        ]
        if text_cols:
            mask = pd.Series(False, index=f.index)
            for c in text_cols[:30]:
                mask |= (
                    f[c].fillna("").astype(str)
                    .str.contains(query, case=False, regex=False)
                )
            f = f[mask]

    return f


def render_canonical_data_viewer(dataset_root: Path):
    page_title(
        "Canonical Schema & Data Viewer",
        "Inspect the WMS-neutral warehouse model, schema, lineage and canonical records used by the digital twin.",
        kicker="Canonical Warehouse Model",
    )

    prod = _production_root(dataset_root)
    st.caption(f"Canonical production root: `{prod}`")

    catalog = _catalog(dataset_root)
    available = catalog[catalog["status"] == "Available"].copy()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Canonical Objects", len(catalog))
    m2.metric("Available", len(available))
    m3.metric("Domains", catalog["domain"].nunique())
    m4.metric("Architecture", "WMS-neutral")

    tabs = st.tabs(["Object Catalog", "Schema Viewer", "Data Viewer", "Lineage"])

    with tabs[0]:
        display = catalog[
            ["domain","object","grain","key","source","status"]
        ].rename(columns={
            "domain":"Domain",
            "object":"Canonical Object",
            "grain":"Grain",
            "key":"Key",
            "source":"Source / Derivation",
            "status":"Status",
        })
        st.dataframe(display, use_container_width=True, hide_index=True)

        with st.expander("Canonical design principles"):
            st.markdown(
                """
- **SAP WM is an adapter/source, not the canonical ontology.**
- SAP **Quant** maps to canonical **InventorySegment**.
- SAP material documents map to **GoodsMovementEvent**.
- LTAP warehouse execution maps to **warehouse-task relationships**.
- Historical optimization and current execution readiness are intentionally separate.
- The same canonical objects can later be populated by SAP EWM or a non-SAP WMS.
                """
            )

    if available.empty:
        with tabs[1]:
            st.warning("No canonical Parquet objects are available yet.")
        with tabs[2]:
            st.warning("No canonical Parquet objects are available yet.")
        with tabs[3]:
            st.warning("No canonical Parquet objects are available yet.")
        return

    object_names = available["object"].tolist()

    with tabs[1]:
        selected = st.selectbox(
            "Canonical object",
            object_names,
            key="canonical_schema_object",
        )
        meta = available[available["object"] == selected].iloc[0]
        df = _read_parquet(meta["path"])

        a,b,c,d = st.columns(4)
        a.metric("Rows", f"{len(df):,}")
        b.metric("Columns", f"{len(df.columns):,}")
        c.metric("Domain", meta["domain"])
        d.metric("Grain", meta["grain"])

        st.markdown(f"**Key:** `{meta['key']}`  \n**Source:** {meta['source']}")
        st.dataframe(
            _schema_profile(df),
            use_container_width=True,
            hide_index=True,
            height=520,
        )

    with tabs[2]:
        selected = st.selectbox(
            "Canonical object",
            object_names,
            key="canonical_data_object",
        )
        meta = available[available["object"] == selected].iloc[0]
        df = _read_parquet(meta["path"])

        filtered = _apply_filters(df, f"canonical_{selected}")

        a,b,c = st.columns(3)
        a.metric("Object Rows", f"{len(df):,}")
        b.metric("Filtered Rows", f"{len(filtered):,}")
        c.metric("Columns", f"{len(df.columns):,}")

        max_rows = st.select_slider(
            "Rows to display",
            options=[25, 50, 100, 250, 500, 1000],
            value=100,
            key=f"canonical_rows_{selected}",
        )

        st.dataframe(
            filtered.head(max_rows),
            use_container_width=True,
            hide_index=True,
            height=560,
        )

        csv = filtered.head(5000).to_csv(index=False).encode("utf-8")
        st.download_button(
            "Export filtered view (up to 5,000 rows)",
            data=csv,
            file_name=f"{selected}_viewer_export.csv",
            mime="text/csv",
            key=f"canonical_export_{selected}",
        )

    with tabs[3]:
        lineage = pd.DataFrame([
            ["Inbound / Outbound Deliveries", "Business demand", "InboundGRProcess / future Order objects", "Business process context"],
            ["MKPF + MSEG", "Inventory events", "GoodsMovementEvent", "GR/reversal event history"],
            ["LTAP", "Warehouse execution", "GRWarehouseTaskBridge", "Putaway/task execution"],
            ["LQUA", "Inventory state", "InventorySegment", "Current quant/location/stock state"],
            ["MARA + MARM + MLGN", "Material master", "MaterialProfile", "Material/UOM/WM attributes"],
            ["MCHA + MCH1", "Batch master", "BatchProfile", "Batch/SLED/manufacture attributes"],
            ["MLGT + T301", "Placement constraints", "MaterialStorageConstraint / StorageTypeConstraint", "Constraint evidence"],
            ["Historical routing + canonical state", "Optimization", "UnifiedSlottingRanking", "Strategic slotting + execution readiness"],
        ], columns=["Source Layer","Domain","Canonical Object","Usage"])

        st.dataframe(lineage, use_container_width=True, hide_index=True)

        st.markdown(
            """
**Current architecture**

`WMS source adapters → Canonical warehouse model → Digital twin → Replay / What-if / Optimization`

The viewer is read-only. It does not write back to SAP or modify canonical Parquet data.
            """
        )
