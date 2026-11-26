# v51.2B.8.9 — Storage Type Is Bin Metadata Only

## Modeling invariant
Storage Type is a WMS attribute of a bin/location. It is not a physical rack, aisle, rack-face, or geometry discriminator.

## Physical grouping
Designer rack faces are now grouped only by:
- physical_aisle_id
- WMS aisle
- LEFT/RIGHT side

Mixed storage types remain together on the same physical rack face.

## Metadata retained
Each bin keeps its own storage_type. Rack faces may expose storage_type_composition summaries for filtering/analytics only.

## Physical profile
Physical rack profile is attached to the aisle/rack geometry and no longer resolved per storage type during Designer compilation.

## Validation
238 tests pass.
