# v51.2B.8.9.50 — Forklift WMS Bin Label

- Live forklift labels show the SAP/WMS source bin while traveling to a rack pick and while picking.
- PICK_START/PICK_COMPLETE events carry source_bin and material.
- TRAVEL_BEGIN to a pick stop carries target_bin and target_material.
- Selected Forklift inspector shows Pick bin and Material.
- Task generation preserves WMS row metadata so stop-to-bin traceability is deterministic.
