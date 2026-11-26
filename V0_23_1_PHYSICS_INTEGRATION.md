# v0.23.1 Physics Integration

Synthetic demand remains authoritative input. Python DES now owns legal PA2 schematic routing and physical travel time.

Changes:
- legal walkable polyline routes through open corridor -> aisle connector -> aisle entry -> bin depth
- aisle capacity is seized before a picker/forklift enters the aisle
- picker travels back out to the connector before aisle release
- bin column controls aisle depth; bin level remains a service-time input
- Python emits physical effective speed and route geometry on TRAVEL_START
- browser interpolates along Python route polylines; it no longer draws endpoint-to-endpoint shortcuts
- playback 1x/10x/20x/60x changes wall-clock viewing rate only
- 1 SVG warehouse unit is treated as 1 synthetic foot in this calibrated schematic
- route validation rejects bin routes that bypass aisle entry/depth geometry

Run:
python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000
Open: http://127.0.0.1:8000/unified-studio
