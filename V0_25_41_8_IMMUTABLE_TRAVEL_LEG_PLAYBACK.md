# v0.25.41.8 — Immutable Travel-Leg Playback

- Each TRAVEL_BEGIN creates one immutable visual trajectory from the DES-selected `path_nodes`.
- Visual progress is based on the fixed DES travel start/estimated end and cumulative route distance.
- Streaming future events cannot change the geometry or denominator of an active travel leg.
- Genuine DES wait/block gaps between edge traversals are subtracted from moving time, so real stops remain visible.
- EDGE_ENTER/EDGE_EXIT remain authoritative for DES traffic/control but do not write visual X/Y.
- Live simulation renders travel paths as clean continuous lines with round joins; graph connector/access nodes are not required as visible simulation objects.
