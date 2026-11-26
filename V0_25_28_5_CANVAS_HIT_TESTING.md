# v0.25.28.5 — Canvas-level Manual Connect Hit Testing

Manual Connect no longer depends on SVG child click handlers. A single capture-phase pointer dispatcher on the main canvas performs geometric hit testing for all three phases.

- Step 1: nearest selected-path endpoint within a 34px screen tolerance.
- Step 2: nearest compatible route segment within a 30px screen tolerance.
- Step 3: nearest point on the selected target route within a 34px screen tolerance.
- Manual-connect overlays are visual only and cannot intercept input.
- State transitions remain Endpoint → Target Route → Connection Point.
