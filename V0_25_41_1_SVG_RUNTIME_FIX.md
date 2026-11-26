# v0.25.41.1 — SVG Runtime Fix

Fixes the Unified Live Simulation startup failure:
`Cannot set properties of null (setting 'innerHTML')`.

Root cause: the page defines the simulation canvas as `<svg id="svg">`, while the v0.25.41 replay JavaScript looked it up as `simsvg`. This made the authoritative SVG reference null and caused `baseDraw()` to fail at `S.innerHTML=''` before DES replay could render.

Change: bind the replay renderer to the existing `svg` element. No DES, graph, routing, layout, demand, or resource logic changed.
