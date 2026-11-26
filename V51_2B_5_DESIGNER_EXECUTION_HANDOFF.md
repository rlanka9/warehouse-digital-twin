# v51.2B.5 — Designer Execution Handoff

Spatial Master now hands mapped WMS structures directly into the existing Designer.

## Generated Designer-native objects
- One travel path per `physical_aisle_id`.
- One independent controlled-aisle object per physical aisle (`capacity=1` by default).
- One rack object per mapped rack face.
- WMS bin IDs mapped into Designer rack/bay/level bins.
- Rack access generated only on the face that actually borders its assigned physical aisle.

## Operational semantics
Multi-aisle generation remains an authoring convenience only. Neighboring aisles receive different control IDs and may operate concurrently. Opposite rack faces sharing one physical aisle share that aisle's control resource.

## Coordinate policy
Spatial Master retains image-space aisle/rack-face geometry. Rack depth, aisle width and other physical profile attributes remain in feet. Designer converts those dimensions using its calibrated `feet_per_px`, so image pixels are not treated as feet.

## Workflow
1. Digest WMS and select hierarchy.
2. Review WMS aisles and storage profile.
3. Map/generate independent physical aisles and virtual bins.
4. Click **Send Generated Aisles + Racks to Designer**.
5. Designer creates aisle paths, controlled aisles, rack faces and mapped bins.
6. Connect generated aisle endpoints to the main/cross travel network where needed.
7. Validate Layout, then Apply to Simulation.

The handoff intentionally does not fabricate main/cross-aisle connectivity. That remains authoritative Designer geometry and must be connected/validated before DES execution.
