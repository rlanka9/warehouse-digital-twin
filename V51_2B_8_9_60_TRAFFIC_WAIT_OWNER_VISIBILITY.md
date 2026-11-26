# v51.2B.8.9.60 — Exact Traffic Wait Ownership Visibility

- Tracks exact forklift ownership for canonical physical segments and junctions.
- `SEGMENT_WAIT_BEGIN` and `JUNCTION_WAIT_BEGIN` now include `current_owner`.
- Live Resources and Selected Forklift panels show the exact blocked segment/junction, owner forklift, wait node, requested edge, queue position, and wait start time.
- Canvas task label shows `WAIT SEGMENT/JUNCTION · OWNER FORKLIFT-xxx`.
- Ownership is cleared when the physical reservation is released.
