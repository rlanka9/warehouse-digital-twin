# v51.2B.8.9.57 — Single-writer forklift playback

- Forklift SVG position is now owned by one renderer function only.
- Per-forklift pose state persists across browser animation frames instead of being blindly rewritten from reconstructed event history.
- Tiny sub-pixel position oscillations from refreshed event buffers are ignored.
- `AISLE_WAIT_BEGIN` latches the forklift at the aisle-mouth position; later buffered travel events cannot move it while waiting.
- `AISLE_GRANTED` releases the visual hold and normal edge-faithful movement resumes.
- Pose state is cleared on layout/scenario reset.
