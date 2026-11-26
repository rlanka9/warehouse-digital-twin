# v0.25.28.7 — Explicit Endpoint Buttons

Manual path connection no longer requires clicking endpoint geometry on the SVG canvas.

Workflow:
1. Select a travel path.
2. Click **Connect to Path Manually**.
3. Click **START endpoint** or **END endpoint** in the left Actions panel.
4. Choose the compatible target route on the canvas or candidate list.
5. Click the exact connection point on the selected route.

START/END circles on the canvas are visual indicators only. This removes endpoint hit-testing and SVG event-layer dependencies from the first transition.
