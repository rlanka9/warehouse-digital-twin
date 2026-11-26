# v0.25.28.6 — Manual Connect document-capture fix

Manual Connect no longer depends on SVG child pointer dispatch or model-space click tolerance.

- A document-level capture listener receives the pointer before SVG child handlers.
- Step 1 compares the pointer to endpoint positions in browser screen pixels.
- Step 2 compares the pointer to compatible route segments in browser screen pixels.
- Step 3 uses the same screen-space route hit test, then projects to the route for the junction.
- Hit tolerances remain stable regardless of zoom/viewBox scaling.
- Existing project data and manual-connect visual overlays are unchanged.
