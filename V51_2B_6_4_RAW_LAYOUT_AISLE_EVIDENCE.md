# v51.2B.6.4 — Raw Layout Aisle Evidence

This release makes the warehouse drawing a second evidence source for aisle construction.

## Principle

WMS remains the source of bin identity and logical aisle composition. The raw layout may add physical evidence such as printed aisle numbers. Drawing text is never silently accepted as truth; it is reconciled with WMS aisle IDs and requires confirmation before publish.

## Workflow

1. Digest WMS bin master.
2. Choose optional zone interpretation.
3. Load raw warehouse drawing.
4. Optionally mark a drawing analysis region around the selected rack/zone area.
5. Analyze printed aisle labels on the drawing.
6. Compare drawing labels against WMS aisle IDs.
7. Review MATCHED / AMBIGUOUS / NOT_FOUND results.
8. Manually confirm a drawing label with one click when automatic detection is unavailable or unclear.
9. Select/build the WMS aisle module.
10. Place the aisle in the zone and carry the drawing-evidence provenance into the Spatial Master mapping.

## Portability

Automatic label detection uses local OCR only when available. It is optional. Manual label evidence provides a portable fallback and keeps the core WMS-first workflow independent of OCR availability.

## Important behavior

- Repeated aisle numbers across zones are not automatically collapsed.
- Analysis can be scoped to a selected drawing region to reduce ambiguity.
- Numeric drawing annotations that do not match the current WMS aisle set remain unmatched evidence.
- Layout evidence is persisted with the module placement anchor for traceability.
