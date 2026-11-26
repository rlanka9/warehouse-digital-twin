from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from padc_app.spatial.bin_parser_v2 import parse_warehouse_bin


ZONE_LAYOUT = {
    "E": {"x0": 20,  "x1": 300, "y0": 420, "y1": 700},
    "W": {"x0": 360, "x1": 680, "y0": 420, "y1": 700},
    "P": {"x0": 20,  "x1": 300, "y0": 50,  "y1": 350},
    "R": {"x0": 380, "x1": 650, "y0": 50,  "y1": 350},
}


def _ensure_structure(frame: pd.DataFrame) -> pd.DataFrame:
    df = frame.copy()

    bin_col = None
    for candidate in (
        "storage_bin",
        "STORAGE_BIN",
        "LGPLA",
        "raw_bin",
    ):
        if candidate in df.columns:
            bin_col = candidate
            break

    if bin_col is None:
        raise KeyError(
            "No storage-bin column found in parsed bin data."
        )

    structure_fields = [
        "zone",
        "aisle",
        "aisle_pair",
        "side",
        "column",
        "row",
    ]

    if all(field in df.columns for field in structure_fields):
        return df

    rows = []
    for value in df[bin_col]:
        parsed = parse_warehouse_bin(value)
        rows.append(
            parsed.to_dict()
            if parsed
            else {
                "zone": "",
                "aisle": np.nan,
                "aisle_pair": np.nan,
                "side": "",
                "column": np.nan,
                "row": np.nan,
            }
        )

    parsed_df = pd.DataFrame(rows)

    for field in structure_fields:
        if field not in df.columns:
            df[field] = parsed_df[field]

    return df


def prepare_structured_heat_data(
    parsed_bins: pd.DataFrame,
    travel_bins: pd.DataFrame,
) -> pd.DataFrame:
    bins = _ensure_structure(parsed_bins)

    for c in (
        "storage_type",
        "storage_bin",
        "zone",
        "side",
    ):
        if c in bins.columns:
            bins[c] = bins[c].astype(str)
        if c in travel_bins.columns:
            travel_bins[c] = travel_bins[c].astype(str)

    travel_cols = [
        "storage_type",
        "storage_bin",
        "pick_count",
        "route_distance_ft",
        "travel_burden_ft",
    ]

    heat = bins.merge(
        travel_bins[
            [c for c in travel_cols if c in travel_bins.columns]
        ],
        on=["storage_type", "storage_bin"],
        how="left",
    )

    for c in (
        "aisle",
        "aisle_pair",
        "column",
        "row",
        "pick_count",
        "route_distance_ft",
        "travel_burden_ft",
    ):
        heat[c] = pd.to_numeric(
            heat[c],
            errors="coerce",
        )

    heat["pick_count"] = heat["pick_count"].fillna(0)
    heat["route_distance_ft"] = heat["route_distance_ft"].fillna(0)
    heat["travel_burden_ft"] = heat["travel_burden_ft"].fillna(0)

    return heat


def map_structured_bins(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Display mapping based on confirmed PA2 bin structure.

    aisle_pair -> physical aisle corridor
    even aisle -> left rack face
    odd aisle  -> right rack face
    column     -> longitudinal position along the aisle
    row        -> rack-face vertical position
    """
    outputs = []

    for zone, spec in ZONE_LAYOUT.items():
        part = frame[
            (frame["zone"].astype(str) == zone)
            & frame["aisle_pair"].notna()
            & frame["column"].notna()
            & frame["row"].notna()
        ].copy()

        if part.empty:
            continue

        aisle_pairs = sorted(
            part["aisle_pair"].dropna().astype(int).unique()
        )
        pair_index = {
            pair: index
            for index, pair in enumerate(aisle_pairs)
        }

        pair_count = max(len(aisle_pairs), 1)
        corridor_pitch = (
            spec["x1"] - spec["x0"]
        ) / pair_count

        max_column = max(
            int(part["column"].max()),
            1,
        )
        max_row = max(
            int(part["row"].max()),
            1,
        )

        # A small left/right offset around the physical aisle centerline.
        rack_face_offset = corridor_pitch * 0.18

        part["corridor_index"] = (
            part["aisle_pair"]
            .astype(int)
            .map(pair_index)
        )

        part["aisle_center_x"] = (
            spec["x0"]
            + (
                part["corridor_index"]
                + 0.5
            )
            * corridor_pitch
        )

        # Confirmed parity rule.
        # EVEN aisle = LEFT, ODD aisle = RIGHT.
        part["display_x"] = np.where(
            part["side"].str.upper() == "LEFT",
            part["aisle_center_x"] - rack_face_offset,
            part["aisle_center_x"] + rack_face_offset,
        )

        # Column progresses along the aisle.
        part["display_y"] = (
            spec["y0"]
            + (
                (part["column"] - 0.5)
                / max_column
            )
            * (spec["y1"] - spec["y0"])
        )

        # Row is shown as rack-face height.
        # This is a display mapping of the confirmed row number;
        # actual physical row height can later replace ROW_HEIGHT_FT.
        ROW_HEIGHT_FT = 2.5
        part["display_z"] = (
            part["row"]
            * ROW_HEIGHT_FT
        )

        part["row_height_status"] = "ASSUMED_2_5FT_PER_ROW"

        outputs.append(part)

    if not outputs:
        return pd.DataFrame()

    return pd.concat(
        outputs,
        ignore_index=True,
    )


def _zone_floor(fig, zone, spec):
    fig.add_trace(
        go.Scatter3d(
            x=[
                spec["x0"],
                spec["x1"],
                spec["x1"],
                spec["x0"],
                spec["x0"],
            ],
            y=[
                spec["y0"],
                spec["y0"],
                spec["y1"],
                spec["y1"],
                spec["y0"],
            ],
            z=[0, 0, 0, 0, 0],
            mode="lines",
            line=dict(
                color="rgba(255,150,70,0.55)",
                width=3,
            ),
            hoverinfo="skip",
            showlegend=False,
        )
    )


def _aisle_guides(fig, zone_frame):
    corridors = (
        zone_frame[
            [
                "aisle_pair",
                "aisle_center_x",
                "display_y",
            ]
        ]
        .dropna()
        .groupby(
            ["aisle_pair", "aisle_center_x"],
            as_index=False,
        )
        .agg(
            y_min=("display_y", "min"),
            y_max=("display_y", "max"),
        )
    )

    for _, row in corridors.iterrows():
        x = float(row["aisle_center_x"])
        fig.add_trace(
            go.Scatter3d(
                x=[x, x],
                y=[
                    float(row["y_min"]) - 4,
                    float(row["y_max"]) + 4,
                ],
                z=[0.5, 0.5],
                mode="lines",
                line=dict(
                    color="rgba(75,145,235,0.50)",
                    width=5,
                ),
                hoverinfo="skip",
                showlegend=False,
            )
        )


def render_structured_rack_heatmap(
    parsed_bins: pd.DataFrame,
    travel_bins: pd.DataFrame,
    *,
    baseline=None,
    slotting=None,
    key_prefix="pa2_structured",
):
    baseline = baseline or {}
    slotting = slotting or {}

    heat = prepare_structured_heat_data(
        parsed_bins,
        travel_bins,
    )
    mapped = map_structured_bins(heat)

    if mapped.empty:
        st.warning(
            "No bins matched the confirmed Zone/Aisle/Column/Row format."
        )
        return None

    st.markdown("### Structured Rack Heatmap")
    st.caption(
        "Bin position now follows the confirmed PA2 structure: "
        "Zone → Aisle → LEFT/RIGHT rack face → Column → Row."
    )

    c1, c2, c3, c4 = st.columns(
        [1.3, 1.3, 1.4, 1.0]
    )

    metric = c1.selectbox(
        "Heat metric",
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

    view = c2.selectbox(
        "View",
        ["Rack Perspective", "Top Down"],
        key=f"{key_prefix}_view",
    )

    zones = c3.multiselect(
        "Zones",
        list(ZONE_LAYOUT),
        default=list(ZONE_LAYOUT),
        key=f"{key_prefix}_zones",
    )

    active_only = c4.toggle(
        "Picked only",
        value=True,
        key=f"{key_prefix}_picked",
    )

    filtered = mapped[
        mapped["zone"].isin(zones)
    ].copy()

    if active_only:
        filtered = filtered[
            filtered["pick_count"] > 0
        ].copy()

    if filtered.empty:
        st.warning("No bins match current filters.")
        return None

    values = filtered[metric].astype(float)

    low = float(values.min())
    high = float(values.quantile(0.96))
    if high <= low:
        high = float(values.max())
    if high <= low:
        high = low + 1

    normalized = (
        (values - low)
        / (high - low)
    ).clip(0, 1)

    filtered["marker_size"] = (
        3.0
        + np.sqrt(normalized)
        * 8.0
    )

    fig = go.Figure()

    for zone in zones:
        _zone_floor(
            fig,
            zone,
            ZONE_LAYOUT[zone],
        )

        zone_frame = mapped[
            mapped["zone"] == zone
        ]

        if not zone_frame.empty:
            _aisle_guides(
                fig,
                zone_frame,
            )

    # Full rack slot background.
    background = mapped[
        mapped["zone"].isin(zones)
    ]

    if len(background) > 18000:
        background = background.sample(
            18000,
            random_state=42,
        )

    fig.add_trace(
        go.Scatter3d(
            x=background["display_x"],
            y=background["display_y"],
            z=background["display_z"],
            mode="markers",
            marker=dict(
                size=1.8,
                color="rgba(95,130,175,0.18)",
            ),
            hoverinfo="skip",
            name="Rack slots",
        )
    )

    custom = filtered[
        [
            "storage_type",
            "storage_bin",
            "zone",
            "aisle",
            "aisle_pair",
            "side",
            "column",
            "row",
            "pick_count",
            "route_distance_ft",
            "travel_burden_ft",
        ]
    ].to_numpy()

    fig.add_trace(
        go.Scatter3d(
            x=filtered["display_x"],
            y=filtered["display_y"],
            z=filtered["display_z"],
            mode="markers",
            customdata=custom,
            marker=dict(
                size=filtered["marker_size"],
                color=values.clip(upper=high),
                cmin=low,
                cmax=high,
                colorscale="Turbo",
                opacity=0.96,
                line=dict(
                    width=0.4,
                    color="rgba(255,255,255,.75)",
                ),
                colorbar=dict(
                    title={
                        "travel_burden_ft": "Travel<br>Burden",
                        "pick_count": "Pick<br>Count",
                        "route_distance_ft": "Route<br>Distance",
                    }[metric],
                    thickness=14,
                    len=0.64,
                ),
            ),
            hovertemplate=(
                "<b>%{customdata[1]}</b><br>"
                "Storage Type: %{customdata[0]}<br>"
                "Zone: %{customdata[2]}<br>"
                "Aisle: %{customdata[3]:.0f}<br>"
                "Physical Corridor: %{customdata[4]:.0f}<br>"
                "Rack Side: %{customdata[5]}<br>"
                "Column: %{customdata[6]:.0f}<br>"
                "Row: %{customdata[7]:.0f}<br><br>"
                "Historical Picks: %{customdata[8]:,.0f}<br>"
                "Route Distance: %{customdata[9]:,.0f} ft<br>"
                "Travel Burden: %{customdata[10]:,.0f} ft"
                "<extra></extra>"
            ),
            name="Historical activity",
        )
    )

    # Zone labels.
    for zone in zones:
        spec = ZONE_LAYOUT[zone]
        subset = filtered[
            filtered["zone"] == zone
        ]
        if subset.empty:
            continue

        fig.add_trace(
            go.Scatter3d(
                x=[(spec["x0"] + spec["x1"]) / 2],
                y=[(spec["y0"] + spec["y1"]) / 2],
                z=[60],
                mode="text",
                text=[
                    f"<b>{zone}</b><br>"
                    f"{int(subset['pick_count'].sum()):,} picks"
                ],
                textfont=dict(
                    size=16,
                    color="white",
                ),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    if view == "Top Down":
        camera = dict(
            eye=dict(x=0, y=0, z=2.4),
            projection=dict(
                type="orthographic"
            ),
        )
        z_aspect = 0.10
    else:
        camera = dict(
            eye=dict(
                x=1.35,
                y=-1.55,
                z=1.15,
            )
        )
        z_aspect = 0.22

    fig.update_layout(
        height=720,
        margin=dict(
            l=0,
            r=0,
            t=10,
            b=0,
        ),
        paper_bgcolor="#09111d",
        scene=dict(
            bgcolor="#09111d",
            camera=camera,
            aspectmode="manual",
            aspectratio=dict(
                x=1,
                y=0.98,
                z=z_aspect,
            ),
            xaxis=dict(
                showticklabels=False,
                title="",
                showgrid=False,
                zeroline=False,
                backgroundcolor="#0d1724",
                showbackground=True,
            ),
            yaxis=dict(
                showticklabels=False,
                title="",
                showgrid=False,
                zeroline=False,
                backgroundcolor="#0d1724",
                showbackground=True,
            ),
            zaxis=dict(
                title="Rack Row",
                color="#cad5df",
                gridcolor="#27364a",
                showbackground=False,
            ),
        ),
        legend=dict(
            orientation="h",
            font=dict(
                color="white",
            ),
        ),
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        config={
            "displaylogo": False,
            "scrollZoom": True,
        },
    )

    k1, k2, k3, k4 = st.columns(4)

    k1.metric(
        "Structured Bins",
        f"{len(mapped):,}",
    )
    k2.metric(
        "Active Bins",
        f"{(mapped['pick_count'] > 0).sum():,}",
    )
    k3.metric(
        "Aisle Corridors",
        f"{mapped[['zone','aisle_pair']].drop_duplicates().shape[0]:,}",
    )
    k4.metric(
        "Parsing Rule",
        "Even=L / Odd=R",
    )

    st.markdown("#### Example Bin Interpretation")

    example = parse_warehouse_bin("W020312")
    if example:
        st.code(
            "W020312\n"
            "Zone       = W\n"
            "Aisle      = 02\n"
            "Rack Side  = LEFT (even aisle)\n"
            "Corridor   = 01 (aisles 01/02)\n"
            "Column     = 03\n"
            "Row        = 12"
        )

    return filtered
