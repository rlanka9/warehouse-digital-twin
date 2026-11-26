# v0.25.30 — Logical Bin Mapping

Adds a persistent logical storage-bin layer between rack geometry and physical rack-access routing.

## Bin identity
- Each rack materializes `bays × levels` logical bins.
- Stable internal ID: `BIN:<rack-id>:B<bay>:L<level>`.
- Generated display name: `<rack-name>-B##-L##`.
- `bin_name` is independently editable through mapping import and can hold SAP `LGPLA`.
- Optional mapping metadata: source system, warehouse number (`LGNUM`), storage type (`LGTYP`).

## Mapping import
Layout Designer > Bin Mapping accepts `.csv` or `.xlsx`.
Required columns (aliases supported): Rack, Bay, Level, Bin Name/SAP Bin/Storage Bin/LGPLA.
Optional: Warehouse/LGNUM, Storage Type/LGTYP, Source System.

The import updates business names only; stable simulation IDs and rack/bay/level coordinates do not change.

## DES integration
Logical bins resolve to their rack/bay physical access node. Level is task metadata and does not create an artificial horizontal routing node. Demand is weighted across reachable logical bins, while physical travel remains on the rack-access/travel graph.
