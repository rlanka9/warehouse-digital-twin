# v51.2B.8.9.54 — Bin Validator Search / Highlight Fix

Fixes the Designer Bin Validator result-rendering crash caused by the missing `safe()` HTML-escape helper.

Exact WMS/SAP bin searches now complete the intended workflow: result card, mapping detail, rack selection, canvas zoom, and bin/access-node overlay.

Example: search `P086501`, click **Validate All Bins**, and Designer selects the authoritative mapping, zooms to its rack/bay, marks the bin-side point and access point, and draws the connector between them.
