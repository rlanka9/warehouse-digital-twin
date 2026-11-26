# v51.2B.4 — Independent Physical Aisles

## Principle
Multi-aisle generation is an authoring shortcut only. It must never create a shared operational lock across multiple physical aisles.

Each generated physical aisle is a first-class object with:
- stable `physical_aisle_id`
- centerline start/end geometry
- capacity (default 1)
- `passing_allowed=false` by default
- service mode and aisle width
- left/right rack-face bindings
- lock scope = this aisle only

Bins and access points reference exactly one `physical_aisle_id`.

If paired WMS aisle values are opposite rack faces, they share the same physical aisle ID. The neighboring physical aisle receives a different ID and may be occupied concurrently.

## Example
WMS aisle faces 01/02 -> `PA::W::400::001`
WMS aisle faces 03/04 -> `PA::W::400::002`

Forklift A in `PA::W::400::001` does not block Forklift B from `PA::W::400::002`.
A second forklift requesting `PA::W::400::001` waits until the first exits.

## UI terminology
`Zone / Rack Block Mapping` is replaced by `Multi-Aisle Layout Generation` to make clear that grouping is for layout authoring only.
