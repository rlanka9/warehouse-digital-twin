from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


HEAT_SCALES = {
    "Turbo": "Turbo",
    "Red-Yellow-Blue": "RdYlBu_r",
    "Inferno": "Inferno",
    "Plasma": "Plasma",
}


def _numeric(frame: pd.DataFrame, columns):
    result = frame.copy()
    for column in columns:
        if column in result.columns:
            result[column] = pd.to_numeric(
                result[column],
                errors="coerce",
            ).fillna(0.0)
    return result


def _prepare_data(
    parsed_bins: pd.DataFrame,
    travel_bins: pd.DataFrame,
) -> pd.DataFrame:
    left = parsed_bins.copy()
    right = travel_bins.copy()

    for column in ("storage_type", "storage_bin", "zone"):
        if column in left:
            left[column] = left[column].astype(str)
        if column in right:
            right[column] = right[column].astype(str)

    required_heat = [
        "storage_type",
        "storage_bin",
        "pick_count",
        "route_distance_ft",
        "travel_burden_ft",
    ]

    available = [
        column
        for column in required_heat
        if column in right.columns
    ]

    merged = left.merge(
        right[available],
        on=["storage_type", "storage_bin"],
        how="left",
    )

    return _numeric(
        merged,
        [
            "x",
            "y",
            "z",
            "pick_count",
            "route_distance_ft",
            "travel_burden_ft",
        ],
    )


def render_3d_heatmap(
    parsed_bins: pd.DataFrame,
    travel_bins: pd.DataFrame,
    *,
    key_prefix: str = "pa2_3d",
):
    """Render an interactive warehouse 3D heatmap in Streamlit."""

    frame = _prepare_data(
        parsed_bins,
        travel_bins,
    )

    st.markdown("### 3D Warehouse Heatmap")
    st.caption(
        "Rotate, zoom and inspect individual SAP storage bins. "
        "Heat can represent pick frequency, route distance or total travel burden."
    )

    control_a, control_b, control_c, control_d = st.columns(
        [1.35, 1.35, 1.35, 1.0]
    )

    metric = control_a.selectbox(
        "Heat metric",
        [
            "travel_burden_ft",
            "pick_count",
            "route_distance_ft",
        ],
        format_func=lambda value: {
            "travel_burden_ft": "Travel Burden",
            "pick_count": "Pick Frequency",
            "route_distance_ft": "Route Distance",
        }[value],
        key=f"{key_prefix}_metric",
    )

    scale_name = control_b.selectbox(
        "Heat palette",
        list(HEAT_SCALES),
        index=0,
        key=f"{key_prefix}_palette",
    )

    marker_mode = control_c.selectbox(
        "3D representation",
        ["Rack Locations", "Heat Towers"],
        key=f"{key_prefix}_mode",
    )

    active_only = control_d.toggle(
        "Picked bins only",
        value=True,
        key=f"{key_prefix}_active",
    )

    filters_a, filters_b, filters_c = st.columns(
        [1.3, 1.6, 1.1]
    )

    zones = sorted(
        frame["zone"].dropna().astype(str).unique()
    )
    chosen_zones = filters_a.multiselect(
        "Zones",
        zones,
        default=zones,
        key=f"{key_prefix}_zones",
    )

    storage_types = sorted(
        frame["storage_type"]
        .dropna()
        .astype(str)
        .unique()
    )
    chosen_types = filters_b.multiselect(
        "Storage types",
        storage_types,
        default=storage_types,
        key=f"{key_prefix}_types",
    )

    vertical_exaggeration = filters_c.slider(
        "Vertical exaggeration",
        min_value=1.0,
        max_value=15.0,
        value=4.0,
        step=0.5,
        key=f"{key_prefix}_zscale",
    )

    filtered = frame[
        frame["zone"].astype(str).isin(chosen_zones)
        & frame["storage_type"].astype(str).isin(chosen_types)
    ].copy()

    if active_only:
        filtered = filtered[
            filtered["pick_count"] > 0
        ].copy()

    if filtered.empty:
        st.warning(
            "No bins match the selected filters."
        )
        return

    # Preserve true Z while making low-level differences visible.
    filtered["display_z"] = (
        filtered["z"]
        * vertical_exaggeration
    )

    metric_values = filtered[metric].astype(float)

    # Bubble size is independent of heat color.
    if marker_mode == "Rack Locations":
        size_source = filtered["pick_count"].clip(lower=0)
        max_size_source = max(
            float(size_source.max()),
            1.0,
        )
        filtered["marker_size"] = (
            3.5
            + 11.5
            * (
                size_source
                / max_size_source
            ).pow(0.5)
        )
    else:
        # Towers make high-burden locations visually obvious.
        min_value = float(metric_values.min())
        max_value = float(metric_values.max())
        span = max(
            max_value - min_value,
            1e-9,
        )
        normalized = (
            metric_values - min_value
        ) / span

        filtered["marker_size"] = (
            4.0
            + 16.0
            * normalized.pow(0.5)
        )

        # Lift the marker in Z to create a 3D "tower" effect.
        x_span = max(
            float(filtered["x"].max() - filtered["x"].min()),
            100.0,
        )
        tower_height = (
            normalized
            * x_span
            * 0.14
        )

        filtered["display_z"] = (
            filtered["display_z"]
            + tower_height
        )

    custom = filtered[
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

    fig = go.Figure()

    # Low-opacity warehouse footprint so inactive geometry is still visible.
    background = frame[
        frame["zone"].astype(str).isin(chosen_zones)
        & frame["storage_type"].astype(str).isin(chosen_types)
    ].copy()

    # Down-sample only the background if needed.
    if len(background) > 12000:
        background = background.sample(
            12000,
            random_state=42,
        )

    fig.add_trace(
        go.Scatter3d(
            x=background["x"],
            y=background["y"],
            z=background["z"] * vertical_exaggeration,
            mode="markers",
            marker=dict(
                size=1.4,
                color="#89919c",
                opacity=0.12,
            ),
            hoverinfo="skip",
            name="All SAP bins",
        )
    )

    fig.add_trace(
        go.Scatter3d(
            x=filtered["x"],
            y=filtered["y"],
            z=filtered["display_z"],
            mode="markers",
            customdata=custom,
            marker=dict(
                size=filtered["marker_size"],
                color=metric_values,
                colorscale=HEAT_SCALES[scale_name],
                opacity=0.90,
                colorbar=dict(
                    title={
                        "travel_burden_ft": "Travel<br>Burden",
                        "pick_count": "Pick<br>Count",
                        "route_distance_ft": "Route<br>Distance",
                    }[metric],
                    thickness=15,
                    len=0.72,
                ),
                line=dict(
                    width=0.4,
                    color="rgba(255,255,255,.55)",
                ),
            ),
            hovertemplate=(
                "<b>%{customdata[0]} / %{customdata[1]}</b><br>"
                "Zone: %{customdata[2]}<br>"
                "Historical Picks: %{customdata[3]:,.0f}<br>"
                "Route Distance: %{customdata[4]:,.1f} ft<br>"
                "Travel Burden: %{customdata[5]:,.1f} ft<br>"
                "X/Y/Z: %{customdata[6]:,.1f} / "
                "%{customdata[7]:,.1f} / "
                "%{customdata[8]:,.1f}<extra></extra>"
            ),
            name="Heat locations",
        )
    )

    # Zone labels.
    zone_summary = (
        frame.groupby("zone", dropna=False)
        .agg(
            x=("x", "median"),
            y=("y", "median"),
            z=("z", "max"),
            picks=("pick_count", "sum"),
        )
        .reset_index()
    )

    zone_summary = zone_summary[
        zone_summary["zone"].astype(str).isin(
            chosen_zones
        )
    ]

    fig.add_trace(
        go.Scatter3d(
            x=zone_summary["x"],
            y=zone_summary["y"],
            z=(
                zone_summary["z"]
                * vertical_exaggeration
                + 20
            ),
            mode="text",
            text=[
                f"<b>{zone}</b><br>{int(picks):,} picks"
                for zone, picks
                in zip(
                    zone_summary["zone"],
                    zone_summary["picks"],
                )
            ],
            textfont=dict(
                size=13,
                color="white",
            ),
            hoverinfo="skip",
            showlegend=False,
        )
    )

    fig.update_layout(
        height=820,
        margin=dict(
            l=0,
            r=0,
            t=30,
            b=0,
        ),
        paper_bgcolor="#0b0f17",
        plot_bgcolor="#0b0f17",
        legend=dict(
            orientation="h",
            x=0.02,
            y=0.99,
            bgcolor="rgba(0,0,0,0)",
            font=dict(color="white"),
        ),
        scene=dict(
            bgcolor="#0b0f17",
            xaxis=dict(
                title="X (ft)",
                color="#d1d5db",
                backgroundcolor="#111827",
                gridcolor="#273244",
                showbackground=True,
            ),
            yaxis=dict(
                title="Y (ft)",
                color="#d1d5db",
                backgroundcolor="#111827",
                gridcolor="#273244",
                showbackground=True,
            ),
            zaxis=dict(
                title="Z / Heat Elevation",
                color="#d1d5db",
                backgroundcolor="#111827",
                gridcolor="#273244",
                showbackground=True,
            ),
            aspectmode="data",
            camera=dict(
                eye=dict(
                    x=1.45,
                    y=-1.65,
                    z=1.15,
                )
            ),
        ),
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        config={
            "displaylogo": False,
            "scrollZoom": True,
            "modeBarButtonsToRemove": [
                "lasso3d",
            ],
        },
    )

    k1, k2, k3, k4 = st.columns(4)

    k1.metric(
        "Displayed Active Bins",
        f"{len(filtered):,}",
    )
    k2.metric(
        "Historical Picks",
        f"{filtered['pick_count'].sum():,.0f}",
    )
    k3.metric(
        "Travel Burden",
        f"{filtered['travel_burden_ft'].sum()/1000:,.1f}k ft",
    )
    k4.metric(
        "Avg Route / Active Bin",
        f"{filtered['route_distance_ft'].mean():,.1f} ft",
    )

    st.markdown("#### Highest-Burden Locations")

    st.dataframe(
        filtered.sort_values(
            "travel_burden_ft",
            ascending=False,
        )[
            [
                "storage_type",
                "storage_bin",
                "zone",
                "pick_count",
                "route_distance_ft",
                "travel_burden_ft",
            ]
        ].head(25),
        use_container_width=True,
        hide_index=True,
    )
