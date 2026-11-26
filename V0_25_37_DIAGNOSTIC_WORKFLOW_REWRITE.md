# v0.25.37 — Diagnostic Workflow Rewrite

- One **Analyze Network** action owns the full diagnostic workflow.
- Immediate visible `Analyzing network…` state before graph computation.
- Analysis yields the first issue automatically; no separate Show Diagnostics step.
- Previous/Next auto-trigger analysis if no cache exists.
- JavaScript errors are surfaced in the diagnostic panel instead of failing silently.
- Cached issue navigation remains fast.
