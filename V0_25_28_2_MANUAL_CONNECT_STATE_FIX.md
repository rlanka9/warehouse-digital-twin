# v0.25.28.2 — Manual Connect State + Step 3 Fix

- Manual Connect is now a persistent selected tool in the left Actions menu.
- The button displays the live phase: ① Endpoint, ② Target Route, ③ Connection Point.
- A single `manualConnectPhase` state drives the menu and canvas workflow.
- Step 3 target-route hit corridor increased to 48 SVG units and uses a crosshair cursor.
- The selected target route remains strongly highlighted during Step 3.
- Clicking the active Manual Connect button again or pressing Esc cancels and resets the workflow.
- Project load resets transient manual-connect state without touching project objects.
