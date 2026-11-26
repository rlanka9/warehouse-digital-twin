# v0.25.10 Travel Network Authoring UX

Improves warehouse travel-network drawing without changing the project or DES schema.

## Changes
- Clear three-step Travel Network instructions in the left palette.
- Persistent on-canvas drawing guidance for the active resource mode.
- Live path preview from the last committed point to the cursor.
- Smart-snap preview remains active while drawing.
- Enter finishes a travel path; Escape cancels the in-progress path; double-click still finishes.
- Rack bay access points are emphasized as green automatic routing points.
- When a rack is selected, generated access points are labeled by bay number.
- Existing rack access-point generation continues to split the DES travel graph at each bay access location, so users normally only draw the aisle path rather than manually placing every rack-column node.

## Validation
- JavaScript syntax check passed.
- Existing Python regression suite: 170 passed.
