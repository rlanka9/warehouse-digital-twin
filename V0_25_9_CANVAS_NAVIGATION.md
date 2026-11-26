# v0.25.9 Canvas Navigation

This patch removes native center-canvas scrolling as the primary navigation mechanism and makes the warehouse canvas behave like a layout/CAD viewport.

## Added
- Fit Warehouse with working margin outside warehouse bounds.
- Fit Selection.
- 100% view.
- Mouse-wheel zoom centered at the pointer.
- Shift + mouse wheel horizontal pan.
- Middle-button drag pan.
- Space + left-drag pan.
- Collapsible Tools and Objects/Properties side panels.
- Viewport aspect recalculation when side panels are collapsed/expanded.
- SVG screen-to-world coordinate conversion using the SVG CTM, so drawing/selecting remains accurate with responsive canvas sizing.

## Changed
- Center canvas no longer relies on browser/native scrollbars.
- SVG fills the available center workspace.
- Panning may move beyond warehouse edges, giving users room to edit objects at the boundaries.

## Compatibility
No DES API or project-file schema changes are introduced by this patch.
