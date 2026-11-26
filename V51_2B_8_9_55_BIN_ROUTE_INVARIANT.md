# v51.2B.8.9.55 — Authoritative Bin → Route Invariant

This build closes the WMS-bin-to-DES-route integrity gap exposed by P086501.

For every authoritative WMS/SAP pick the runtime now validates three layers before travel begins:

1. WMS bin identity and authoritative Spatial Master access ID (for example `ACCESS::PA2:500:P086501`).
2. The executable rack-face access node produced by the applied Designer graph.
3. The actual DES route destination for the pick.

The compiled bin catalog is the explicit translation between the Spatial Master access identity and the executable Designer graph node. If the actual task destination does not equal the executable node for the bin, the runtime emits `BIN_ROUTE_MISMATCH` and blocks the pick.

Successful checks emit `BIN_ROUTE_VALIDATED`.

The live forklift inspector shows:
- Pick bin
- Authoritative access
- Expected executable access
- Actual route destination
- Physical aisle
- Mapping check PASS/FAIL

The compiler now preserves `source_access_node_id`, `source_physical_aisle_id`, and the resolved `source_executable_access_node_id` in each WMS pick row so the runtime does not have to infer the relationship later.
