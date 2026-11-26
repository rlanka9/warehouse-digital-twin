# v51.2B.8.9.58 — Physical Collision Reservations

- Adds canonical physical segment reservations shared by both travel directions.
- Forklift/AGV/AMR capacity is one vehicle per physical segment, preventing head-on overlap and stacking on the same segment.
- Adds capacity-one junction reservations for network nodes with degree >= 3; a vehicle reserves the destination junction before entering the incoming segment.
- Adds SEGMENT_WAIT_BEGIN / SEGMENT_GRANTED and JUNCTION_WAIT_BEGIN / JUNCTION_GRANTED events.
- Live playback holds a waiting vehicle at its current node with WAITING FOR TRAFFIC until the physical reservation is granted.
- Existing single-occupancy aisle entrance gate remains authoritative for rack aisles.
