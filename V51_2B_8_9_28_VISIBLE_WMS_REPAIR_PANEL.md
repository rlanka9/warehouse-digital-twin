# v51.2B.8.9.28 — Visible WMS Network Repair Panel

When Simulation opens Designer from WMS Network Coverage, Designer now enters an explicit WMS Network Repair mode.

## Changes
- Adds a dedicated **WMS Network Repair** panel at the top of the Designer right sidebar.
- Automatically opens the right sidebar for `wmsdiag=1` handoffs.
- Automatically loads the latest workload network diagnostic.
- Focuses the first WMS workload issue and zooms to its suggested bridge.
- Shows affected TO rows, rack/aisle group, bridge gap and safety classification.
- Provides **Accept Bridge**, **Reject**, **Previous**, **Next**, and **Accept All Safe Bridges** controls directly in the repair panel.
- Keeps affected racks highlighted in red and the proposed bridge rendered as a red-to-green marker.
- Existing generic Network Diagnostics controls remain available in the left sidebar.

This change addresses a UX issue where the diagnostic payload could be loaded but the repair controls were buried low in the generic Network section and therefore appeared to be missing.
