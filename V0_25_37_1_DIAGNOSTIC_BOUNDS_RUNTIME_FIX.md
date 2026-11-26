# v0.25.37.1 — Diagnostic Bounds Runtime Fix

- Adds a self-contained `diagnosticBoundsFromPoints()` helper to the Travel Path Designer.
- Diagnostic disconnected-section bounds and issue zooming no longer depend on an undefined global `boundsFromPoints`.
- Handles missing/invalid point arrays defensively and returns `{x,y,w,h}` expected by `fitBounds`.
- Keeps the v0.25.37 Analyze Network workflow unchanged.
