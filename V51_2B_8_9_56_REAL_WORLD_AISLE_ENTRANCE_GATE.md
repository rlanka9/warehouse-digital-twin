# v51.2B.8.9.56 — Real-world aisle entrance gate

Rack-serving physical aisles now behave as one-forklift physical corridors.

- Physical rack aisles are forced to control capacity 1.
- A forklift requests the aisle at the boundary node before entering the first controlled edge.
- If occupied, AISLE_WAIT_BEGIN is emitted immediately with entry node, owner and queue position.
- The waiting forklift remains at the entrance and is shown as WAITING FOR AISLE.
- Queueing is FIFO through the DES Resource queue.
- AISLE_GRANTED is emitted only after the previous owner releases the aisle.
- The aisle lease is retained through rack travel and pick dwell and released only when the forklift exits the physical aisle.
- Runtime raises AISLE_ENTRY_WITHOUT_LOCK if a controlled edge is ever entered without the corresponding aisle lease.
- AISLE_GRANTED / AISLE_WAIT_BEGIN events are retained in summary logging for auditability.

Regression: 372 tests pass.
