# Phase 2 Warehouse Graph Assumptions

Validate these points with warehouse operations and engineering peers.

1. Bin addresses are assumed to follow:
   `Zone + Aisle + Bay + Level`.

2. Numeric parsing currently assumes:
   - first two digits = aisle
   - next two digits = bay
   - final two digits = level

3. The first letter of the storage bin is treated as the warehouse zone when
   no explicit LAGP zone is maintained.

4. All bins within a parsed aisle are assumed to be reachable in ascending
   bay order.

5. Adjacent aisles are assumed to connect through a cross aisle.

6. The current graph contains one synthetic Shipping Area 916 anchor.

7. The shipping anchor is assumed to connect directly to every zone.

8. SAP LAGP X/Y/Z coordinates take priority when non-zero. At PADC, those
   coordinates are currently empty.

9. Virtual coordinates are generated from:
   - aisle spacing = 12 feet
   - bay spacing = 4 feet
   - level spacing = 2 feet
   - zone separation = 100 feet

10. Manhattan distance is used for graph edges.

11. Vertical travel is currently represented as a distance penalty only.
    Elevators, lifts, stairs, and mezzanine access paths are not yet modeled.

12. Blocked bins remain in the graph but are marked with `is_blocked=true`.
    Routing does not yet exclude them.

13. Storage-type compatibility is not part of graph construction; it remains
    a slotting rule.

14. The graph represents physical accessibility, not current inventory.

15. Forklift-only aisles, one-way aisles, pedestrian restrictions, and
    congestion are not yet represented.
