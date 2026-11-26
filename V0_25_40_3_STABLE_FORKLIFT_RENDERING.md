# v0.25.40.3 — Stable Forklift Rendering

- Keeps exactly one persistent SVG group/marker per forklift.
- DES snapshot updates change marker targets instead of recreating markers.
- Uses requestAnimationFrame for smooth rendering independent of DES polling.
- Interpolates only while a forklift remains on the same authoritative graph edge.
- Edge transitions snap to the new authoritative edge position rather than drawing a diagonal shortcut.
- Selection updates panels/routes without restarting forklift interpolation.
