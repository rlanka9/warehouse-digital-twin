from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st


# Display-only zone rectangles based on the supplied PA2 floor plan.
# These are intentionally separate from the simulation graph coordinates.
ZONE_LAYOUT = {
    "E": {"x0": 0, "x1": 300, "y0": 420, "y1": 700},
    "W": {"x0": 355, "x1": 675, "y0": 420, "y1": 700},
    "P": {"x0": 0, "x1": 300, "y0": 40, "y1": 355},
    "R": {"x0": 375, "x1": 650, "y0": 40, "y1": 350},
}

ZONE_TITLES = {
    "E": "E",
    "W": "W",
    "P": "P",
    "R": "R",
}


def _num(frame, columns):
    frame = frame.copy()
    for c in columns:
        if c in frame.columns:
            frame[c] = pd.to_numeric(
                frame[c], errors="coerce"
            ).fillna(0.0)
    return frame


def prepare_heat_data(parsed_bins, travel_bins):
    bins = parsed_bins.copy()
    heat = travel_bins.copy()

    for c in ("storage_type", "storage_bin", "zone"):
        if c in bins.columns:
            bins[c] = bins[c].astype(str)
        if c in heat.columns:
            heat[c] = heat[c].astype(str)

    cols = [
        "storage_type",
        "storage_bin",
        "pick_count",
        "route_distance_ft",
        "travel_burden_ft",
    ]

    merged = bins.merge(
        heat[[c for c in cols if c in heat.columns]],
        on=["storage_type", "storage_bin"],
        how="left",
    )

    merged = _num(
        merged,
        [
            "x", "y", "z",
            "pick_count",
            "route_distance_ft",
            "travel_burden_ft",
        ],
    )

    return merged


def _robust_normalize(series):
    values = pd.to_numeric(
        series, errors="coerce"
    ).fillna(0.0)

    low = float(values.quantile(0.02))
    high = float(values.quantile(0.98))

    if high <= low:
        low = float(values.min())
        high = float(values.max())

    if high <= low:
        return pd.Series(
            np.full(len(values), 0.5),
            index=values.index,
        )

    return ((values.clip(low, high) - low) / (high - low)).clip(0, 1)


def map_to_floorplan(frame):
    """Map each zone into the supplied PA2 floor-plan rectangle."""
    mapped = []

    for zone, spec in ZONE_LAYOUT.items():
        part = frame[
            frame["zone"].astype(str) == zone
        ].copy()

        if part.empty:
            continue

        # Preserve the internal ordering implied by the existing inferred coordinates,
        # while decoupling the display from global coordinate outliers.
        nx = _robust_normalize(part["x"])
        ny = _robust_normalize(part["y"])

        part["display_x"] = (
            spec["x0"]
            + nx * (spec["x1"] - spec["x0"])
        )
        part["display_y"] = (
            spec["y0"]
            + ny * (spec["y1"] - spec["y0"])
        )

        mapped.append(part)

    if not mapped:
        return pd.DataFrame()

    return pd.concat(
        mapped,
        ignore_index=True,
    )


def _zone_outline_trace(zone, spec):
    x0, x1 = spec["x0"], spec["x1"]
    y0, y1 = spec["y0"], spec["y1"]

    return go.Scatter3d(
        x=[x0, x1, x1, x0, x0],
        y=[y0, y0, y1, y1, y0],
        z=[0, 0, 0, 0, 0],
        mode="lines",
        line=dict(
            color="rgba(245,160,90,0.58)",
            width=3,
        ),
        hoverinfo="skip",
        showlegend=False,
    )


def _rack_guide_traces(zone, spec):
    """Create visual rack/aisle guides so the plot reads like a warehouse."""
    traces = []
    x0, x1 = spec["x0"], spec["x1"]
    y0, y1 = spec["y0"], spec["y1"]

    aisle_counts = {
        "E": 9,
        "W": 13,
        "P": 9,
        "R": 8,
    }
    count = aisle_counts.get(zone, 8)

    for i in range(count):
        x = x0 + (i + 0.5) * (x1 - x0) / count
        traces.append(
            go.Scatter3d(
                x=[x, x],
                y=[y0 + 8, y1 - 8],
                z=[0.3, 0.3],
                mode="lines",
                line=dict(
                    color="rgba(60,130,230,0.42)",
                    width=5,
                ),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    return traces


def render_layout_heatmap(
    parsed_bins: pd.DataFrame,
    travel_bins: pd.DataFrame,
    *,
    baseline: dict | None = None,
    slotting: dict | None = None,
    key_prefix="pa2_layout_3d",
):
    raw = prepare_heat_data(
        parsed_bins,
        travel_bins,
    )
    mapped = map_to_floorplan(raw)

    if mapped.empty:
        st.warning(
            "No E/W/P/R bins were found in the current parsed bin data."
        )
        return

    baseline = baseline or {}
    slotting = slotting or {}

    top = st.columns([1.1, 1.1, 1.1, 1.1, 1.1, 1.1])

    picks = int(
        baseline.get(
            "pick_event_count",
            baseline.get("event_count", mapped["pick_count"].sum()),
        )
        or 0
    )
    total_distance = float(
        baseline.get(
            "total_distance_ft",
            mapped["travel_burden_ft"].sum(),
        )
        or 0
    )
    avg_pick = float(
        baseline.get(
            "average_distance_per_pick_ft",
            total_distance / picks if picks else 0,
        )
        or 0
    )
    pph = float(
        baseline.get("picks_per_labor_hour", 0)
        or 0
    )
    unique_bins = int(
        baseline.get(
            "unique_source_bins",
            (mapped["pick_count"] > 0).sum(),
        )
        or 0
    )

    top[0].metric("Total Picks", f"{picks:,}")
    top[1].metric("Total Travel", f"{total_distance:,.0f} ft")
    top[2].metric("Avg Travel / Pick", f"{avg_pick:,.1f} ft")
    top[3].metric("Picks / Labor Hour", f"{pph:,.2f}")
    top[4].metric("Unique Bins Visited", f"{unique_bins:,}")
    top[5].metric(
        "Travel Reduction",
        f"{slotting.get('gross_distance_reduction_pct', 0):.2f}%"
        if slotting
        else "—",
    )

    st.markdown("### 3D Warehouse Heatmap")

    control1, control2, control3, control4 = st.columns(
        [1.4, 1.3, 1.2, 1.2]
    )

    metric = control1.selectbox(
        "Metric",
        [
            "travel_burden_ft",
            "pick_count",
            "route_distance_ft",
        ],
        format_func=lambda x: {
            "travel_burden_ft": "Travel Burden",
            "pick_count": "Pick Frequency",
            "route_distance_ft": "Route Distance",
        }[x],
        key=f"{key_prefix}_metric",
    )

    view = control2.selectbox(
        "View",
        ["3D Perspective", "Top Down"],
        key=f"{key_prefix}_view",
    )

    mode = control3.selectbox(
        "Visualization",
        ["Rack Heatmap", "Heat Towers"],
        key=f"{key_prefix}_mode",
    )

    top_n = control4.selectbox(
        "Hottest bins",
        [100, 250, 500, 1000, "All"],
        index=2,
        key=f"{key_prefix}_topn",
    )

    filter1, filter2, filter3 = st.columns(
        [1.5, 1.5, 1.0]
    )

    zones = filter1.multiselect(
        "Zones",
        list(ZONE_LAYOUT),
        default=list(ZONE_LAYOUT),
        key=f"{key_prefix}_zones",
    )

    storage_types = sorted(
        mapped["storage_type"].astype(str).unique()
    )
    selected_types = filter2.multiselect(
        "Storage Types",
        storage_types,
        default=storage_types,
        key=f"{key_prefix}_types",
    )

    labels = filter3.toggle(
        "Show Labels",
        value=True,
        key=f"{key_prefix}_labels",
    )

    active = mapped[
        mapped["zone"].isin(zones)
        & mapped["storage_type"].astype(str).isin(
            selected_types
        )
        & (mapped["pick_count"] > 0)
    ].copy()

    if active.empty:
        st.warning("No active pick bins match the filters.")
        return

    active = active.sort_values(
        metric,
        ascending=False,
    )

    if top_n != "All":
        active = active.head(int(top_n)).copy()

    metric_values = active[metric].astype(float)
    low = float(metric_values.min())
    high = float(metric_values.quantile(0.96))
    if high <= low:
        high = float(metric_values.max())
    if high <= low:
        high = low + 1.0

    normalized = (
        (metric_values - low)
        / (high - low)
    ).clip(0, 1)

    if mode == "Rack Heatmap":
        active["heat_z"] = 4.0 + normalized * 10.0
        active["marker_size"] = 4.5 + np.sqrt(normalized) * 8.5
    else:
        active["heat_z"] = 5.0 + normalized * 45.0
        active["marker_size"] = 5.0 + np.sqrt(normalized) * 11.0

    fig = go.Figure()

    for zone in zones:
        spec = ZONE_LAYOUT[zone]
        fig.add_trace(
            _zone_outline_trace(zone, spec)
        )
        for rack_trace in _rack_guide_traces(
            zone, spec
        ):
            fig.add_trace(rack_trace)

    # Low-opacity complete bin footprint.
    footprint = mapped[
        mapped["zone"].isin(zones)
        & mapped["storage_type"].astype(str).isin(
            selected_types
        )
    ].copy()

    if len(footprint) > 12000:
        footprint = footprint.sample(
            12000,
            random_state=42,
        )

    fig.add_trace(
        go.Scatter3d(
            x=footprint["display_x"],
            y=footprint["display_y"],
            z=np.ones(len(footprint)) * 1.2,
            mode="markers",
            marker=dict(
                size=1.5,
                color="rgba(80,125,190,0.25)",
            ),
            hoverinfo="skip",
            name="SAP bins",
        )
    )

    # Heat stems improve depth perception.
    stems = active.head(min(300, len(active)))
    sx, sy, sz = [], [], []
    for _, row in stems.iterrows():
        sx.extend(
            [row["display_x"], row["display_x"], None]
        )
        sy.extend(
            [row["display_y"], row["display_y"], None]
        )
        sz.extend(
            [1.0, row["heat_z"], None]
        )

    fig.add_trace(
        go.Scatter3d(
            x=sx,
            y=sy,
            z=sz,
            mode="lines",
            line=dict(
                color="rgba(170,185,205,0.22)",
                width=2,
            ),
            hoverinfo="skip",
            showlegend=False,
        )
    )

    custom = active[
        [
            "storage_type",
            "storage_bin",
            "zone",
            "pick_count",
            "route_distance_ft",
            "travel_burden_ft",
            "x",
            "y",
            "z",
        ]
    ].to_numpy()

    fig.add_trace(
        go.Scatter3d(
            x=active["display_x"],
            y=active["display_y"],
            z=active["heat_z"],
            mode="markers",
            customdata=custom,
            marker=dict(
                size=active["marker_size"],
                color=metric_values.clip(upper=high),
                cmin=low,
                cmax=high,
                colorscale="Turbo",
                opacity=0.96,
                colorbar=dict(
                    title={
                        "travel_burden_ft": "Travel<br>Burden",
                        "pick_count": "Pick<br>Count",
                        "route_distance_ft": "Route<br>Distance",
                    }[metric],
                    thickness=14,
                    len=0.63,
                ),
                line=dict(
                    width=0.4,
                    color="rgba(255,255,255,.65)",
                ),
            ),
            hovertemplate=(
                "<b>Storage Type %{customdata[0]}</b><br>"
                "Bin: %{customdata[1]}<br>"
                "Zone: %{customdata[2]}<br>"
                "Pick Count: %{customdata[3]:,.0f}<br>"
                "Route Distance: %{customdata[4]:,.0f} ft<br>"
                "Travel Burden: %{customdata[5]:,.0f} ft<br>"
                "<br><i>Raw inferred X/Y/Z:</i> "
                "%{customdata[6]:.1f} / %{customdata[7]:.1f} / %{customdata[8]:.1f}"
                "<extra></extra>"
            ),
            name="Activity heat",
        )
    )

    if labels:
        for zone in zones:
            spec = ZONE_LAYOUT[zone]
            zone_active = active[
                active["zone"] == zone
            ]
            picks_zone = int(
                zone_active["pick_count"].sum()
            )
            fig.add_trace(
                go.Scatter3d(
                    x=[(spec["x0"] + spec["x1"]) / 2],
                    y=[(spec["y0"] + spec["y1"]) / 2],
                    z=[62],
                    mode="text",
                    text=[
                        f"<b>{ZONE_TITLES[zone]}</b><br>"
                        f"{picks_zone:,} picks"
                    ],
                    textfont=dict(
                        size=17,
                        color="white",
                    ),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )

    if view == "Top Down":
        camera = dict(
            eye=dict(x=0, y=0, z=2.35),
            up=dict(x=0, y=1, z=0),
            projection=dict(type="orthographic"),
        )
    else:
        camera = dict(
            eye=dict(x=1.30, y=-1.55, z=1.18),
            projection=dict(type="perspective"),
        )

    fig.update_layout(
        height=690,
        margin=dict(l=0, r=0, t=10, b=0),
        paper_bgcolor="#09111d",
        legend=dict(
            orientation="h",
            font=dict(color="white"),
            bgcolor="rgba(0,0,0,0)",
        ),
        scene=dict(
            bgcolor="#09111d",
            camera=camera,
            aspectmode="manual",
            aspectratio=dict(
                x=1.0,
                y=0.95,
                z=0.18 if mode == "Rack Heatmap" else 0.28,
            ),
            xaxis=dict(
                title="",
                range=[-25, 720],
                showticklabels=False,
                showgrid=False,
                zeroline=False,
                showbackground=True,
                backgroundcolor="#0d1724",
            ),
            yaxis=dict(
                title="",
                range=[0, 735],
                showticklabels=False,
                showgrid=False,
                zeroline=False,
                showbackground=True,
                backgroundcolor="#0d1724",
            ),
            zaxis=dict(
                title="",
                range=[0, 72],
                showticklabels=False,
                showgrid=False,
                zeroline=False,
                showbackground=False,
            ),
        ),
    )

    left, right = st.columns([4.4, 1.2])

    with left:
        st.plotly_chart(
            fig,
            use_container_width=True,
            config={
                "displaylogo": False,
                "scrollZoom": True,
            },
        )

    with right:
        st.markdown("#### Bin Details")
        hottest = active.iloc[0]
        st.caption(
            "Hover any point in the map. The highest-burden bin "
            "for the current filters is summarized below."
        )
        st.metric(
            "Storage Bin",
            str(hottest["storage_bin"]),
        )
        st.write(
            f"**Storage Type:** {hottest['storage_type']}"
        )
        st.write(
            f"**Zone:** {hottest['zone']}"
        )
        st.write(
            f"**Pick Count:** {int(hottest['pick_count']):,}"
        )
        st.write(
            f"**Route Distance:** {hottest['route_distance_ft']:,.0f} ft"
        )
        st.error(
            f"Travel Burden: {hottest['travel_burden_ft']:,.0f} ft"
        )

        if slotting:
            st.markdown("#### Scenario")
            st.write(
                f"Travel improvement: "
                f"**{slotting.get('gross_distance_reduction_pct', 0):.2f}%**"
            )
            st.write(
                f"Materials moved: "
                f"**{slotting.get('materials_in_plan', 0)}**"
            )

    return active
