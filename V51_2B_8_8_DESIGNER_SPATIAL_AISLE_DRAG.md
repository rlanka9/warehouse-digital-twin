# v51.2B.8.8 — Designer Spatial Aisle Group Drag

Spatial-Master-managed aisles can now be repositioned directly on the Designer canvas.

## Behavior
- In Select/Edit mode, drag the imported aisle centerline, controlled aisle, or either rack face.
- The entire `physical_aisle_id` group moves together.
- Left/right rack faces, aisle path, controlled aisle region, bins, and regenerated access points stay synchronized.
- WMS identities and sparse bin mappings are unchanged.
- Right/middle drag and Space+drag continue to pan the canvas.
- Manual/non-Spatial Designer objects retain their original independent drag behavior.

Use this after Spatial compilation to visually align each generated aisle group with the background CAD/layout. Numeric Spatial Aisle Geometry controls remain available for precise refinement.
