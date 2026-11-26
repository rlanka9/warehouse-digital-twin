# v51.2B.8.9.18 — AI Spatial Master Persistence Fix

## Problem
Data / SAP could fall back to a 135-bin browser snapshot even when the PADC AI Spatial Builder/Designer project contained 24,494 WMS bins. The authoritative context was coupled to Designer/browser synchronization and existed only in server memory.

## Fix
- AI Spatial Builder now owns the authoritative WMS spatial bin context.
- The compact WMS bin master is captured when Spatial Builder compiles/stages the Designer project, before Designer opens.
- The authoritative context is persisted to `.studio_state/current_spatial_context.json` and reloaded after server restarts.
- A smaller Designer/browser context cannot overwrite a larger authoritative Spatial Builder context.
- Data / SAP reads the persisted authoritative context directly. Designer and Apply to Simulation are not prerequisites for reconciliation.
- Browser fallback remains visible only as a diagnostic and is blocked for real-data reconciliation.

## PADC verification
The uploaded PADC warehouse project was checked directly: 74 rack faces and 24,494 WMS bins are preserved by the compact authoritative context.

## Regression
278 tests passing, including persistence/reload and anti-downgrade coverage.
