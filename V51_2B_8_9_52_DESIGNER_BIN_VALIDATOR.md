# v51.2B.8.9.52 — Designer Bin Validator

Adds a first-class WMS/SAP bin validator to Warehouse Layout Designer.

## Validation chain

WMS bin identity → rack / physical bay / level → physical aisle → authoritative access node → compiled rack-access routing node → primary executable network.

## Statuses

- VALID — identity and routing checks pass with no transformation.
- VALID WITH TRANSFORMATION — valid mapping with an explicit WMS-to-physical transformation (for example WMS bay 65 → physical bay 33).
- SUSPICIOUS — mapping is executable but metadata/naming deserves review.
- MISMATCH / UNMAPPED — blocking mapping defect; Apply to Simulation is rejected.

## Designer UX

- Search bins by name, rack, aisle, access node, or status.
- Select a result to zoom/highlight the physical rack and access connection.
- See WMS coordinates, physical coordinates, aisle, access node, routing-node reachability, transformations, warnings and errors.
- Export the complete validation report to CSV.
- Persist a validation summary into the applied runtime snapshot.

## Key checks

- duplicate WMS bin names
- physical aisle presence and bin-name/aisle consistency when decodable
- WMS aisle vs rack aisle
- physical level validity
- authoritative access-node presence and uniqueness
- access-node/location identity consistency
- physical rack access point existence
- compiled rack-access routing-node existence
- reachability in the primary executable network
