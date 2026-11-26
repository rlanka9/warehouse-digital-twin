# v0.25.28.3 — Authoritative Manual Connect

Fixes manual path connection in dense warehouse layouts by moving the three-step workflow to a capture-phase pointer handler.

- Step 1 endpoint handles receive first priority over every other SVG object.
- Step 2 compatible route selection receives first priority and uses an enlarged screen-space hit corridor.
- Step 3 the chosen route receives first priority and uses an enlarged screen-space hit corridor.
- The state indicator remains synchronized: STEP 1 → STEP 2 → STEP 3.
- Existing project data and persistence behavior are unchanged.
