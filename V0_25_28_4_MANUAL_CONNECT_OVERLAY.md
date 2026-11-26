# v0.25.28.4 — Dedicated Manual Connect Overlay

Manual path connection no longer depends on normal SVG path/access-point hit handling.

- STEP 1: two topmost 28px endpoint targets are created only for Manual Connect.
- STEP 2: compatible routes get dedicated topmost selection overlays.
- STEP 3: the chosen route gets a dedicated 52px junction-selection corridor and a live snapped junction marker.
- Underlying warehouse objects are read-only for the manual-connect interaction.
- The legacy pointer-capture workaround is disabled; one overlay state machine owns all three steps.
- Escape cancels from any manual-connect phase.
