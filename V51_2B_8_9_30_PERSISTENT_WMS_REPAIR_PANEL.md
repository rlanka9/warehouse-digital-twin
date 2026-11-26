# v51.2B.8.9.30 — Persistent WMS Network Repair Panel

Fixes a Designer UX defect where the WMS Network Repair panel could remain hidden even when the applied-runtime warehouse and WMS network diagnostic were available.

Changes:
- WMS Network Repair is now always visible at the top of the Designer right sidebar.
- Normal Designer sessions show a clear "No WMS diagnostic loaded" state instead of hiding the panel.
- Added **Load Latest WMS Diagnostic** as an explicit manual fallback.
- Simulation/applied-runtime launches still auto-load the latest WMS network diagnostic.
- Existing Accept Bridge, Reject, Previous/Next, and Accept All Safe Bridges controls are unchanged.
- Visible Designer build label updated to v51.2B.8.9.30.
