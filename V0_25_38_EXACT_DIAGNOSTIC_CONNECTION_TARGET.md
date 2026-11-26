# v0.25.38 — Exact Diagnostic Connection Target

- Fixed disconnected-component diagnostics to retain the actual `targetPath` returned by nearest-primary-network analysis.
- Issue inspector now explicitly shows **Connect from**, **Connect to**, and the physical gap.
- The proposed green target and recommendation use the same target-path object, eliminating the previous contradiction where the canvas selected a route but the inspector said `None found`.
- Starting network analysis cancels any stale manual-connect workflow so old Step 3 banners cannot be mistaken for the diagnostic recommendation.
- Diagnostics remain read-only: this version does not alter the warehouse layout automatically.
