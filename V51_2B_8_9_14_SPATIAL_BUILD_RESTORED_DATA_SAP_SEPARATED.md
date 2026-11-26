# v51.2B.8.9.14 — Spatial Build Restored / Data-SAP Separated

## Correction
v51.2B.8.9.13 repurposed the PADC capability hub as the Data / SAP page and aliased `/spatial-master` to `/data` in product navigation. The Spatial Master implementation itself remained present, but its normal product entry point was effectively hidden.

## v51.2B.8.9.14
- Restores the PADC Capability Hub and its AI Spatial Master card.
- Adds a dedicated `data_sap.html` page for Real WMS input and WM↔Spatial reconciliation.
- `/data` serves Data / SAP.
- `/replay` serves the restored PADC Capability Hub.
- `/spatial-master` remains a dedicated Spatial Master Builder route.
- Adds `Spatial Build` as its own top-level navigation item.
- Removes the incorrect `/spatial-master -> /data` navigation alias.
- Preserves all v8.9.13 Real WMS Data workflow functionality.

## Product flow
Data / SAP → Spatial Build → Designer → Simulation → Experiments / Analytics

Spatial Build is not replaced by Data / SAP; the two capabilities are separate and complementary.
