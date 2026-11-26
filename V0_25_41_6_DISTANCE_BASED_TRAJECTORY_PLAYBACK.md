# v0.25.41.6 — Distance-Based Trajectory Playback

- Python DES remains authoritative for route, edge traversal, waits, tasks and timing.
- Browser no longer resets visual velocity at each small graph edge.
- Each TRAVEL_BEGIN route is converted to one cumulative-distance polyline.
- Visual position uses cumulative moving time against cumulative route distance.
- Genuine DES gaps between EDGE_EXIT and the next EDGE_ENTER remain visible stops.
- Map/layout/network are unchanged.
