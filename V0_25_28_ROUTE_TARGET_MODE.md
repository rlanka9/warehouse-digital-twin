# v0.25.28 — Route Target Mode

Manual path connection is now a three-step workflow designed for crowded warehouse drawings:

1. Select the source path and choose **Connect to Path Manually**.
2. Click the green source endpoint, then choose a compatible target route either on the canvas or from the nearby-route list.
3. With only the chosen route emphasized, click the exact point where the junction should be created.

During target-route selection, background/layout objects are faded and non-interactive, compatible routes receive wide hit corridors, and a candidate panel lists nearby compatible routes by endpoint-to-route distance. Hovering a candidate highlights the route. After a target route is chosen, other paths are faded so the exact junction point can be selected without interference.

Esc cancels the connection mode without changing the network. Existing v0.25.27 project integrity protections remain in place.
