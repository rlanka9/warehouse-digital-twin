from __future__ import annotations

from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from padc_app.spatial.bin_parser_v2 import parse_warehouse_bin


@st.cache_data(show_spinner=False)
def _read_csv(path: str):
    return pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )


def _first_col(frame, candidates):
    return next((c for c in candidates if c in frame.columns), None)


def _numeric(series):
    return pd.to_numeric(series, errors="coerce").fillna(0.0)


def _load_inventory_state(root: Path) -> pd.DataFrame:
    generated = root / "results" / "inventory" / "inventory_state.csv"
    if generated.exists():
        frame = pd.read_csv(
            generated,
            dtype={
                "storage_type": str,
                "storage_bin": str,
                "material": str,
                "zone": str,
                "side": str,
            },
            low_memory=False,
        )
        return frame

    lqua_path = root / "raw" / "LQUA.csv"
    if not lqua_path.exists():
        return pd.DataFrame()

    lqua = _read_csv(str(lqua_path))

    storage_type_col = _first_col(lqua, ["LGTYP", "storage_type"])
    bin_col = _first_col(lqua, ["LGPLA", "storage_bin"])
    material_col = _first_col(lqua, ["MATNR", "material"])
    quant_col = _first_col(lqua, ["LQNUM", "quant"])
    quantity_col = _first_col(lqua, ["VERME", "GESME", "quantity"])
    uom_col = _first_col(lqua, ["MEINS", "uom"])
    su_col = _first_col(lqua, ["LENUM", "storage_unit", "storage_unit_number"])
    stock_col = _first_col(lqua, ["BESTQ", "stock_category"])

    if not bin_col or not material_col:
        return pd.DataFrame()

    rows = []
    for _, row in lqua.iterrows():
        storage_bin = str(row[bin_col]).strip().upper()
        parsed = parse_warehouse_bin(storage_bin)

        rows.append({
            "storage_type": str(row[storage_type_col]).strip() if storage_type_col else "",
            "storage_bin": storage_bin,
            "material": str(row[material_col]).strip(),
            "quant": str(row[quant_col]).strip() if quant_col else "",
            "quantity": float(pd.to_numeric(row[quantity_col], errors="coerce") or 0) if quantity_col else 0.0,
            "uom": str(row[uom_col]).strip() if uom_col else "",
            "storage_unit": str(row[su_col]).strip() if su_col else "",
            "stock_category": str(row[stock_col]).strip() if stock_col else "",
            "zone": parsed.zone if parsed else "",
            "aisle": parsed.aisle if parsed else None,
            "aisle_pair": parsed.aisle_pair if parsed else None,
            "side": parsed.side if parsed else "",
            "column": parsed.column if parsed else None,
            "row": parsed.row if parsed else None,
            "bin_parse_status": "PARSED" if parsed else "UNPARSED",
        })

    state = pd.DataFrame(rows)

    picks_path = root / "raw" / "LTAP_OUTBOUND_PICK.csv"
    if picks_path.exists():
        picks = _read_csv(str(picks_path))
        pick_material = _first_col(picks, ["MATNR", "material"])
        pick_bin = _first_col(picks, ["VLPLA", "source_bin", "storage_bin"])

        if pick_material and pick_bin:
            velocity = (
                picks.groupby([pick_material, pick_bin], as_index=False)
                .size()
                .rename(columns={
                    pick_material: "material",
                    pick_bin: "storage_bin",
                    "size": "historical_picks",
                })
            )
            velocity["material"] = velocity["material"].astype(str).str.strip()
            velocity["storage_bin"] = velocity["storage_bin"].astype(str).str.strip().str.upper()

            state = state.merge(
                velocity,
                on=["material", "storage_bin"],
                how="left",
            )

    if "historical_picks" not in state.columns:
        state["historical_picks"] = 0

    state["historical_picks"] = pd.to_numeric(
        state["historical_picks"],
        errors="coerce",
    ).fillna(0)

    return state


def _material_summary(state: pd.DataFrame) -> pd.DataFrame:
    if state.empty:
        return state

    return (
        state.groupby("material", as_index=False)
        .agg(
            quantity=("quantity", "sum"),
            bins=("storage_bin", "nunique"),
            storage_types=("storage_type", "nunique"),
            quants=("quant", "count"),
            historical_picks=("historical_picks", "sum"),
        )
        .sort_values(
            ["historical_picks", "bins"],
            ascending=False,
        )
    )


def render_inventory_twin(root: Path):
    st.markdown("## Inventory Digital Twin")
    st.caption(
        "Current SAP WM inventory state from LQUA, enriched with historical outbound pick activity. "
        "SAP remains the inventory system of record; this page is the spatial/analytical twin."
    )

    state = _load_inventory_state(root)

    if state.empty:
        st.warning(
            "Inventory state is unavailable. Expected raw/LQUA.csv or "
            "results/inventory/inventory_state.csv."
        )
        return

    state["quantity"] = pd.to_numeric(
        state["quantity"],
        errors="coerce",
    ).fillna(0)
    state["historical_picks"] = pd.to_numeric(
        state["historical_picks"],
        errors="coerce",
    ).fillna(0)

    # ------------------------------------------------------------------
    # KPI cards
    # ------------------------------------------------------------------
    c1, c2, c3, c4, c5, c6 = st.columns(6)

    c1.metric("Materials", f"{state['material'].nunique():,}")
    c2.metric("Occupied Bins", f"{state['storage_bin'].nunique():,}")
    c3.metric("Quants", f"{len(state):,}")
    c4.metric(
        "Storage Units",
        f"{state.loc[state['storage_unit'].astype(str).str.strip() != '', 'storage_unit'].nunique():,}"
        if "storage_unit" in state.columns else "—",
    )
    c5.metric(
        "Active Pick Bins",
        f"{state.loc[state['historical_picks'] > 0, 'storage_bin'].nunique():,}",
    )
    c6.metric(
        "Structured Bins",
        f"{state.loc[state['bin_parse_status'] == 'PARSED', 'storage_bin'].nunique():,}",
    )

    # ------------------------------------------------------------------
    # Filters
    # ------------------------------------------------------------------
    st.markdown("### Explore Inventory")

    f1, f2, f3, f4 = st.columns([1.25, 1.25, 1.55, 1.0])

    storage_types = sorted(
        state["storage_type"].dropna().astype(str).unique()
    )
    selected_types = f1.multiselect(
        "Storage Types",
        storage_types,
        default=storage_types,
        key="inventory_types",
    )

    zones = sorted(
        z for z in state["zone"].dropna().astype(str).unique() if z
    )
    selected_zones = f2.multiselect(
        "Zones",
        zones,
        default=zones,
        key="inventory_zones",
    )

    material_search = f3.text_input(
        "Material contains",
        value="",
        key="inventory_material_search",
    )

    active_only = f4.toggle(
        "Historically picked",
        value=False,
        key="inventory_active_only",
    )

    filtered = state[
        state["storage_type"].astype(str).isin(selected_types)
    ].copy()

    if selected_zones:
        filtered = filtered[
            filtered["zone"].astype(str).isin(selected_zones)
        ]

    if material_search.strip():
        filtered = filtered[
            filtered["material"]
            .astype(str)
            .str.contains(
                material_search.strip(),
                case=False,
                na=False,
            )
        ]

    if active_only:
        filtered = filtered[
            filtered["historical_picks"] > 0
        ]

    # ------------------------------------------------------------------
    # Inventory distribution
    # ------------------------------------------------------------------
    left, right = st.columns(2)

    with left:
        st.markdown("### Inventory by Storage Type")
        storage = (
            filtered.groupby("storage_type", as_index=False)
            .agg(
                occupied_bins=("storage_bin", "nunique"),
                materials=("material", "nunique"),
                quants=("quant", "count"),
            )
            .sort_values("occupied_bins", ascending=False)
        )

        fig = px.bar(
            storage,
            x="storage_type",
            y="occupied_bins",
            hover_data=["materials", "quants"],
        )
        fig.update_layout(height=390)
        st.plotly_chart(fig, use_container_width=True)

    with right:
        st.markdown("### Inventory Activity Mix")

        active_bins = (
            filtered.groupby("storage_bin", as_index=False)
            .agg(
                historical_picks=("historical_picks", "sum"),
                materials=("material", "nunique"),
            )
        )

        if len(active_bins):
            active_bins["activity_band"] = pd.cut(
                active_bins["historical_picks"],
                bins=[-1, 0, 2, 5, 10, float("inf")],
                labels=[
                    "No picks",
                    "1–2",
                    "3–5",
                    "6–10",
                    "10+",
                ],
            )

            mix = (
                active_bins["activity_band"]
                .value_counts(sort=False)
                .rename_axis("Activity")
                .reset_index(name="Bins")
            )

            fig = px.pie(
                mix,
                values="Bins",
                names="Activity",
                hole=0.58,
            )
            fig.update_layout(height=390)
            st.plotly_chart(fig, use_container_width=True)

    # ------------------------------------------------------------------
    # Material intelligence
    # ------------------------------------------------------------------
    st.markdown("### Material / Slotting Intelligence")

    materials = _material_summary(filtered)

    if len(materials):
        materials["fragmentation"] = materials["bins"]
        materials["picks_per_bin"] = (
            materials["historical_picks"]
            / materials["bins"].replace(0, 1)
        )

        fig = px.scatter(
            materials.head(500),
            x="bins",
            y="historical_picks",
            size="quants",
            hover_name="material",
            hover_data=[
                "quantity",
                "storage_types",
                "picks_per_bin",
            ],
            title="Historical Pick Velocity vs Inventory Fragmentation",
        )
        fig.update_layout(height=470)
        st.plotly_chart(fig, use_container_width=True)

    # ------------------------------------------------------------------
    # Bin inspector
    # ------------------------------------------------------------------
    st.markdown("### Bin Inventory Inspector")

    bin_options = sorted(
        filtered["storage_bin"].dropna().astype(str).unique()
    )

    if bin_options:
        selected_bin = st.selectbox(
            "Storage Bin",
            bin_options,
            key="inventory_bin_inspector",
        )

        bin_state = filtered[
            filtered["storage_bin"].astype(str) == selected_bin
        ].copy()

        b1, b2, b3, b4, b5 = st.columns(5)
        b1.metric(
            "Materials",
            f"{bin_state['material'].nunique():,}",
        )
        b2.metric(
            "Quants",
            f"{len(bin_state):,}",
        )
        b3.metric(
            "Historical Picks",
            f"{bin_state['historical_picks'].sum():,.0f}",
        )
        b4.metric(
            "Storage Type",
            str(bin_state["storage_type"].iloc[0])
            if len(bin_state) else "—",
        )

        spatial = bin_state.iloc[0] if len(bin_state) else None
        b5.metric(
            "Rack Address",
            (
                f"A{int(spatial['aisle']):02d} / "
                f"{spatial['side']} / "
                f"C{int(spatial['column']):02d} / "
                f"R{int(spatial['row']):02d}"
                if spatial is not None
                and pd.notna(spatial["aisle"])
                and pd.notna(spatial["column"])
                and pd.notna(spatial["row"])
                else "Unparsed"
            ),
        )

        cols = [
            c for c in [
                "material",
                "quantity",
                "uom",
                "quant",
                "storage_unit",
                "stock_category",
                "historical_picks",
                "zone",
                "aisle",
                "side",
                "column",
                "row",
            ]
            if c in bin_state.columns
        ]

        st.dataframe(
            bin_state[cols].sort_values(
                "historical_picks",
                ascending=False,
            ),
            use_container_width=True,
            hide_index=True,
        )

    # ------------------------------------------------------------------
    # Opportunities
    # ------------------------------------------------------------------
    st.markdown("### Inventory Optimization Opportunities")

    opportunities = []

    if len(materials):
        # High-movement fragmented materials
        high_pick_cutoff = materials["historical_picks"].quantile(0.80)
        fragmented = materials[
            (materials["historical_picks"] >= high_pick_cutoff)
            & (materials["bins"] >= 3)
        ].sort_values(
            ["historical_picks", "bins"],
            ascending=False,
        )

        for _, row in fragmented.head(20).iterrows():
            opportunities.append({
                "Opportunity": "Fast mover fragmented across bins",
                "Material": row["material"],
                "Historical Picks": int(row["historical_picks"]),
                "Bins": int(row["bins"]),
                "Why It Matters": (
                    "Candidate for consolidation / forward-slot review."
                ),
            })

        inactive = materials[
            materials["historical_picks"] == 0
        ].sort_values(
            "bins",
            ascending=False,
        )

        for _, row in inactive.head(10).iterrows():
            if int(row["bins"]) > 1:
                opportunities.append({
                    "Opportunity": "No observed outbound picks",
                    "Material": row["material"],
                    "Historical Picks": 0,
                    "Bins": int(row["bins"]),
                    "Why It Matters": (
                        "Review whether prime locations are occupied by slow/non-moving inventory."
                    ),
                })

    if opportunities:
        st.dataframe(
            pd.DataFrame(opportunities),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info(
            "No inventory optimization opportunities matched the current filters."
        )

    with st.expander("Digital twin inventory semantics"):
        st.markdown(
            """
**SAP WM / LQUA remains authoritative.** The digital twin does not post inventory
changes or replace SAP stock logic.

The twin maintains:

- current material/bin/quant representation,
- rack address and physical context,
- historical pick velocity,
- inventory fragmentation,
- hypothetical scenario locations.

Future scenario moves should be stored separately from current SAP state so we can
simulate re-slotting without changing production inventory.
"""
        )
