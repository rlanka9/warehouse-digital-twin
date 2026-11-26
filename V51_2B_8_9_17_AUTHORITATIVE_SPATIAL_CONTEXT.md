# v51.2B.8.9.17 — Authoritative AI Spatial Builder Context

## Problem
Data / SAP was counting bins from the browser `warehouseSimulationStudioProject` draft. Large Spatial projects can exceed browser storage, so this draft may contain only a partial/stale Designer snapshot. In the reported PADC case the page showed 135 WMS Spatial bins while the actual Designer project contains 24,494 bins.

## Fix
- Added an authoritative server-side current Designer/Spatial context.
- Spatial→Designer handoff registers the full compiled WMS bin master server-side.
- Designer also synchronizes a compact bin-only context (no background image/full project payload).
- Data / SAP queries the authoritative server context first.
- Real WMS reconciliation uses the server-side current context (`/api/data/sap/reconcile-current`).
- Browser localStorage is now fallback only and cannot be used to enable real-data reconciliation when authoritative context is missing.
- Data / SAP clearly labels authoritative vs fallback context.

## PADC validation
Actual uploaded Designer project:
- Rack faces: 74
- WMS bins: 24,494

This is the expected bin population for Data / SAP reconciliation.

## Regression
276/276 tests passing.
