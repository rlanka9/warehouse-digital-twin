# v51.2B.8.9.49 — Canonical Aisle Corridor Lock

A visible rack aisle may be represented by multiple Designer path IDs after splits, joins, or repairs. This build groups collinear connected rack-serving path fragments into one canonical physical corridor before DES execution.

- All fragments of one corridor share one capacity-1 control resource.
- Explicit physical_aisle_id / traffic-control semantics remain authoritative.
- Legacy rack-serving paths are grouped geometrically only when they are connected and collinear.
- Main/cross aisles are not merged into rack-serving corridor locks.
- Existing aisle-integrity telemetry remains active for independent post-run validation.

Regression: 353 tests passed.
