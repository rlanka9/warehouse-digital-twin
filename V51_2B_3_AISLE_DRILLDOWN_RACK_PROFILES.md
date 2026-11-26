# v51.2B.3 — Aisle Drill-down + Rack / Storage Profiles

This release makes WMS aisle hierarchy explicit before physical mapping and adds reusable physical storage profiles.

## Workflow
1. Digest WMS bin master.
2. Choose zone interpretation (explicit WMS zone, bin prefix, storage section, or No Zone).
3. Select Zone (optional) and Storage Type.
4. Review actual WMS aisle values, bin counts, exact position values, exact level values, proposed physical corridor and rack face pairing.
5. Define a Rack / Storage Profile for the selected zone/storage-type group.
6. Choose paired-face vs individual-aisle interpretation.
7. Map the full block with first/last service aisles, or use single-aisle mode for exceptions.
8. Generate bins and access points; validate/publish remains the next stage.

## Rack / Storage Profile
Stored independently from drawing X/Y so physical dimensions in feet are not mixed with uncalibrated image pixels.

Attributes:
- preset / rack type
- storage kind (rack/floor)
- bay pitch (ft)
- rack depth (ft)
- level height (ft)
- aisle width (ft)
- access sides
- service mode (forklift/picker/AMR/manual)

Presets included: Pallet Rack, Carton / Shelving, Reel Rack, Floor / Bulk Storage, Custom.

## Aisle review
For each actual WMS aisle, the UI now shows:
- aisle number
- bin count
- exact WMS position values
- exact WMS level values
- proposed physical service-aisle number
- proposed LEFT/RIGHT/CENTER rack face
- paired aisle value, if any

An unmatched final rack face is explicitly visible instead of being silently absorbed into a physical-aisle count.
