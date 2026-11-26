# v0.25.20 — Orthogonal Aisle Connections

- Endpoint-to-trunk connections now project the selected aisle endpoint perpendicular to the selected trunk path instead of using the exact click position.
- Clicking anywhere on the intended compatible trunk is sufficient; the connection geometry is calculated from the aisle orientation.
- Bulk aisle-mouth generation uses the same orthogonal projection logic.
- CONNECT handles were reduced from large labeled controls to small green endpoint handles; details are available through hover/title rather than persistent canvas text.
- Aisle mouths remain real graph junctions and preserve controlled-aisle semantics.
