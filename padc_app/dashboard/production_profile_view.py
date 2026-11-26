from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import streamlit as st

from padc_app.dashboard.te_fiori_theme import page_title, FIORI_PALETTE
from padc_app.dashboard.dashboard_data_paths import production_root


def _csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, low_memory=False) if path.exists() else pd.DataFrame()


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _fig(fig, height=380):
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#fff",
        plot_bgcolor="#fff",
        colorway=FIORI_PALETTE,
        margin=dict(l=20, r=20, t=45, b=25),
        height=height,
    )
    return fig


def render_production_profile(root: Path):
    page_title(
        "Production Data Profile",
        "Profile the staged PA2 production extracts before canonical transformation.",
        "Step 44B · Staged Parquet",
    )

    prod_root = production_root(root)
    staging_dir = prod_root / "staging"
    out = prod_root / "profile"
    summary_path = out / "production_profile_summary.json"

    if not summary_path.exists():
        st.info("Production profiling has not been generated from staged Parquet data yet.")
        st.markdown("### Recommended production profiling flow")
        st.code(
            "python steps\\44a_stage_sap_to_parquet.py `\n"
            "  --raw-root data\\SAP `\n"
            "  --output-dir work\\PA2\\production\\staging\n\n"
            "python steps\\44b_profile_staged_pa2.py `\n"
            "  --staging-dir work\\PA2\\production\\staging `\n"
            "  --output-dir work\\PA2\\production\\profile",
            language="powershell",
        )
        c1, c2 = st.columns(2)
        c1.metric("Staging Folder", "Available" if staging_dir.exists() else "Missing")
        c2.metric("Profile Folder", "Available" if out.exists() else "Missing")
        st.caption(
            "43B raw-file profiling is now treated as a legacy diagnostic path. "
            "The dashboard uses Step 44B staged-Parquet profiling as the production profile."
        )
        return

    summary = _json(summary_path)
    source_profile = _csv(out / "source_profile.csv")
    io_profile = _csv(out / "inbound_outbound_profile.csv")
    delivery_profile = _csv(out / "delivery_profile.csv")
    workload = _csv(out / "process_workload_profile.csv")
    universe = _csv(out / "material_universe_profile.csv")
    rel = _csv(out / "relationship_quality.csv")
    comp = _csv(out / "field_completeness.csv")
    shelf = _csv(out / "batch_shelf_life_profile.csv")

    inbound = summary.get("inbound", {}) or {}
    outbound = summary.get("outbound", {}) or {}

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Sources Loaded", f"{len(summary.get('sources_loaded', [])):,}")
    k2.metric("Material Universe", f"{summary.get('material_universe_count', 0):,}")
    k3.metric("Inbound Deliveries", f"{inbound.get('deliveries', 0):,}")
    k4.metric("Outbound Deliveries", f"{outbound.get('deliveries', 0):,}")
    k5.metric("Relationship Checks", f"{summary.get('relationship_checks', 0):,}")

    st.caption(
        f"Warehouse: {summary.get('warehouse','PA2')} · "
        f"Period: {summary.get('period','')} · "
        f"Staging: {summary.get('staging_dir', str(staging_dir))}"
    )

    st.markdown("### Staged Production Sources")
    if not source_profile.empty:
        st.dataframe(
            source_profile.sort_values("rows", ascending=False),
            use_container_width=True,
            hide_index=True,
        )
        fig = px.bar(
            source_profile.sort_values("rows", ascending=False),
            x="source",
            y="rows",
            hover_data=[
                c for c in [
                    "columns","materials","deliveries","transfer_orders",
                    "quants","batches","bins"
                ]
                if c in source_profile.columns
            ],
            title="Rows by Staged Production Source",
            color_discrete_sequence=FIORI_PALETTE,
        )
        st.plotly_chart(_fig(fig, 430), use_container_width=True)
    else:
        rows = summary.get("source_rows", {})
        if rows:
            x = pd.DataFrame([{"source": k, "rows": v} for k, v in rows.items()])
            st.dataframe(x.sort_values("rows", ascending=False), use_container_width=True, hide_index=True)

    st.markdown("### Business Process Coverage")
    left, right = st.columns(2)

    with left:
        st.markdown("#### Inbound")
        if inbound:
            st.dataframe(pd.DataFrame([
                ["Rows", inbound.get("rows", 0)],
                ["Deliveries", inbound.get("deliveries", 0)],
                ["Materials", inbound.get("materials", 0)],
                ["Plants", inbound.get("plants", 0)],
                ["Storage Locations", inbound.get("storage_locations", 0)],
                ["Delivery Qty", inbound.get("delivery_qty_sum", 0)],
            ], columns=["Metric","Value"]), use_container_width=True, hide_index=True)
        else:
            st.info("Inbound delivery profile not available.")

    with right:
        st.markdown("#### Outbound")
        if outbound:
            st.dataframe(pd.DataFrame([
                ["Rows", outbound.get("rows", 0)],
                ["Deliveries", outbound.get("deliveries", 0)],
                ["Materials", outbound.get("materials", 0)],
                ["Plants", outbound.get("plants", 0)],
                ["Storage Locations", outbound.get("storage_locations", 0)],
                ["Delivery Qty", outbound.get("delivery_qty_sum", 0)],
            ], columns=["Metric","Value"]), use_container_width=True, hide_index=True)
        else:
            st.info("Outbound delivery profile not available.")

    if not workload.empty:
        st.markdown("#### Process Workload")
        st.dataframe(workload, use_container_width=True, hide_index=True)

    st.markdown("### Cross-Table Relationship Quality")
    if not rel.empty:
        st.dataframe(rel, use_container_width=True, hide_index=True)
        if {"relationship","match_pct"}.issubset(rel.columns):
            rr = rel.copy()
            rr["match_pct"] = pd.to_numeric(rr["match_pct"], errors="coerce")
            fig = px.bar(
                rr,
                x="relationship",
                y="match_pct",
                title="Relationship Match %",
                color_discrete_sequence=FIORI_PALETTE,
            )
            fig.update_yaxes(range=[0,100])
            st.plotly_chart(_fig(fig, 420), use_container_width=True)
    else:
        st.info("No relationship-quality file found.")

    st.markdown("### Field Completeness")
    if not comp.empty:
        source_col = "source" if "source" in comp.columns else "table"
        sources = sorted(comp[source_col].dropna().astype(str).unique())
        selected = st.selectbox("Production Source", sources, key="prod_profile_source")
        c = comp[comp[source_col].astype(str) == selected].copy()
        c["population_pct"] = pd.to_numeric(c["population_pct"], errors="coerce")
        fig = px.bar(
            c,
            x="field",
            y="population_pct",
            title=f"{selected} Field Population %",
            color_discrete_sequence=FIORI_PALETTE,
        )
        fig.update_yaxes(range=[0,100])
        st.plotly_chart(_fig(fig, 430), use_container_width=True)
        st.dataframe(c.sort_values("population_pct"), use_container_width=True, hide_index=True)
    else:
        st.info("Field completeness has not been generated.")

    st.markdown("### FIFO / FEFO Data Readiness")
    if not shelf.empty:
        st.dataframe(shelf, use_container_width=True, hide_index=True)
    else:
        st.info("Batch / shelf-life readiness profile is not available.")

    st.markdown("### Material Universe")
    if not universe.empty:
        bool_cols = [
            c for c in [
                "current_inventory","execution","inbound","outbound",
                "in_current_inventory","in_execution_history",
                "has_MARA","has_MARM","has_MLGN","has_MLGT"
            ]
            if c in universe.columns
        ]
        if bool_cols:
            coverage = []
            for col in bool_cols:
                s = universe[col]
                if s.dtype != bool:
                    s = s.astype(str).str.strip().str.lower().isin(["true","1","x","yes"])
                coverage.append({
                    "Attribute": col,
                    "Materials": int(s.sum()),
                    "Coverage %": round(float(s.mean()*100), 2),
                })
            st.dataframe(pd.DataFrame(coverage), use_container_width=True, hide_index=True)

        with st.expander("Browse material universe"):
            st.dataframe(universe.head(5000), use_container_width=True, hide_index=True, height=500)
    else:
        st.info("Material universe profile is not available.")

    if not delivery_profile.empty:
        with st.expander("Delivery profile"):
            st.dataframe(delivery_profile.head(5000), use_container_width=True, hide_index=True, height=500)

    st.info(
        "This page now uses Step 44B outputs from `work\\PA2\\production\\profile`. "
        "Raw Excel extracts are staged once by Step 44A, and repeat profiling runs use Parquet."
    )
