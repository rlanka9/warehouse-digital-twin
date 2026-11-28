# Corridor occupancy proposal

## Runtime foundation in v51.2B.8.9.62.3.3

Traffic Manager builds straight corridor sections from configured graph fragments. Real branches, changes of heading, capacity-limited nodes, and STOP controls delimit sections. A common direction lock follows the authored path across those sections. Each section keeps a FIFO admission queue and an ordered list of physical occupants. Incomplete profiles, picking aisles, and unsupported geometry retain their exclusive policy.

The DES grants monotone longitudinal movement in intervals of up to 24 ft. It uses the predecessor's last committed pose as a lower bound, subtracts both applicable vehicle reaches and policy clearance, and reserves response and braking distance. Each grant accelerates from rest and brakes to rest at or before its endpoint. This deliberately conservative controller can stop more frequently than a real forklift. It bounds clearance between rendered frames, independent of playback speed.

The front stays behind the holding line until the downstream junction grants access. An approaching vehicle takes the path direction lock before entering the protected corridor entrance. The entrance reservation transfers to the following controller and stays held until the rear clears. The entry gap accounts for the distance needed to clear the entrance. STOP dwell begins at the mapped node and runs separately for every vehicle. The outgoing reservation stays held until subsequent motion clears the rear envelope and boundary margin. Validated following sections use footprint-based clearance in place of the exclusive segment's post-traversal headway timer. At an interface with a legacy edge, tail clearance is credited after that edge completes.

The model uses longitudinal envelopes on authored paths. It assumes a vehicle's load state is constant through a following section and supports movement in route order. Turning swept-volume checks, backing or turning around with a tail still in the path, independently planned lane crossings, and network-wide gridlock recovery require additional junction design. The PA2 test vehicle dimensions are fixtures for the model, and production activation needs verified physical inputs.

Main paths carry the shared occupancy policy. A configuration can attach overrides to the authored path under `occupancy_overrides`, keyed by the shared physical segment ID. An override changes only its specified fields and applies to both directions. A short routing subdivision inside a straight corridor uses the full distance between protected boundaries. Simulation can highlight the whole authored path, a directed stretch, or a validated aisle holding point.

For a dedicated queue position, mark a one-way travel path **Dedicated aisle approach** in Designer. Its last link must feed a single capacity-one controlled picking aisle. The holding point is at the start of that link, with a straight, forklift-only one-way feeder from outside the aisle. Supply must include a complete forklift profile. Both links must fit the loaded envelope at the holding point, and every aisle node must have a route to a separate exit with rear clearance. When validated, the feeder's junction reservation transfers to the waiting forklift. The forklift remains at the holding point until the aisle is granted. It keeps the aisle through picking and egress. Management of additional waiting vehicles upstream depends on the layout, so the holding point provides one protected queue position.

New physical profiles default to **Length and width**. Enter the maximum operating dimensions across loaded and unloaded travel. The travel point is the center of that rectangle, and the compiler derives the front and rear reaches. Use **Separate front, rear and loaded dimensions** when the travel point is off center or the load shifts the envelope. Existing profiles with separate measurements open in that mode.

Designer validates physical profiles as you edit them. The editor highlights conflicting measurements and explains the values involved. It blocks saving conflicts and allows incomplete profiles to be saved with a list of fields required for following. Designer validates authored paths with **Check following activation**. Simulation displays the activation result and the latest DES snapshot. Expand a path to see each directed edge, its shared physical segment, assigned profile, fallback reasons, and any live grants or waits. Designer labels predictions separately from live enforcement. The warehouse configuration identity covers graph topology, path policies, traffic controls, physical profiles, and profile assignments. Supply reset can change operating inputs such as fleet size and inherited motion values while retaining this identity. The runtime report shows the effective profile used after reset.

## Configuration foundation in v51.2B.8.9.62.3.2

Designer stores reusable profiles in warehouse supply and occupancy policy on each authored path. The travel pose lies on the path centerline. Front and rear reaches are measured along the vehicle heading from that pose. Their unloaded sum equals vehicle length. Loaded reaches and width bound the vehicle plus load. Blank dimensions stay unspecified. Explicit forklift motion values already in supply can fill missing speed, acceleration, service deceleration, and turning speed.

Profiles use feet, seconds, feet per second, and feet per second squared. Convert meters to feet by dividing by 0.3048 and mph to feet per second by multiplying by 5280/3600. The conservative bumper-to-bumper requirement is minimum physical clearance plus follower speed times response delay plus follower speed squared divided by twice its service deceleration. It assumes an immediately stationary leader. A same-edge center-distance estimate can be converted to footprint clearance only when the leader rear and follower front reaches are known for their respective load states.

Compilation validates both directed edges together and reports the authored and compiled modes separately from exclusive runtime enforcement. Directional lanes are a planned configuration. For .62.3.3, complete authoritative vehicle envelopes and braking inputs, validate corridor geometry and holding points, and implement the movement authority and regression plan below.

## Reproduced behavior

At 66 s in a replay of the applied PA2 workload, the follower waited at the entrance to a 136.626 ft corridor segment while the leader approached a STOP at its far end. Both vehicles requested the same directed edge. The physical segment reservation has capacity one across both directions. The leader also held the downstream junction. The follower had yet to request that junction because segment acquisition comes first. The authored corridor width is 4 ft. Vehicle envelopes and validated passing width are unavailable.

The current minimum separation setting extends the segment hold after travel and STOP dwell by a time computed from configured spacing and speed. This does not measure front-to-rear clearance. Increasing directed edge capacity alone leaves the physical segment gate, the downstream junction gate, and the directed edge gate as separate potential constraints.

## Proposed occupancy modes

| Path setting | Admission and movement |
| --- | --- |
| EXCLUSIVE_SINGLE_VEHICLE | Default for legacy paths. Preserve exclusive control for narrow picking aisles and use this mode whenever required geometry or braking data is missing. |
| SAME_DIRECTION_FOLLOWING | Maintain a direction lock for the entire single-lane corridor. Admit additional vehicles only in the active direction, with a verified clear entry envelope and a safe stopping envelope. Hand direction to queued opposing traffic after the corridor drains. |
| DIRECTIONAL_LANES | Author physical lane centerlines, widths, direction, merges and shared conflict areas. Apply following rules per lane and reserve crossings and merges. Validate swept envelopes before allowing opposing traffic on parallel lanes. |

## Implementation sequence

1. Extend the Designer spatial master and graph compiler with stable corridor/lane identities across graph subdivisions, path orientation, and validated holding locations. Persist the mode with the project. Compile a conservative exclusive configuration for existing projects.
2. Add vehicle length, width, loaded braking limits, reaction latency, and swept turning envelope to supply and motion configuration. Project vehicle fronts and rears onto the same oriented path coordinate. Carry footprints across adjacent edges and through bends. Treat a route divergence or merge as a conflict until the rear clears it.
3. In Traffic Manager, maintain ordered lane occupancy and time-bounded movement authorities. For a stationary or instantly stopping leader, require room for policy clearance, follower reaction travel and braking distance. Recompute at entry, speed changes, stops, merges and reservation changes. A follower may advance only to its authorized stopping position. Enforce FIFO or bounded direction batches to prevent starvation.
4. Keep junction reservations and STOP dwell. Split the corridor approach into a following region and a protected junction approach with an explicit stop line. A follower may approach a denied junction only as far as a safe holding point. Grant junction entry when the conflict area and downstream space are available. Release it after the vehicle rear clears. Define acquisition order and test for gridlock and spillback.
5. Publish timestamped authorized motion intervals, queue reasons, projected center distance and footprint clearance from the DES. Use those intervals for both event evidence and playback. Introduce the new admission logic behind explicit path configuration after replay comparison against exclusive mode.

## Required regressions before enabling following

- Two vehicles on a long corridor, with measured minimum bumper clearance throughout acceleration, cruising, braking, and the leader's mandatory STOP.
- Different loaded speeds and braking limits, delayed response, zero-speed leader, and short adjacent graph edges. Verify clearance between events as well as at event boundaries.
- Opposing arrivals on a single lane, fair direction handover, independent directional lanes, and merge/crossing protection.
- Full downstream junction, spillback, rear clearance at a turn, narrow-aisle exclusion, and recovery after a denied grant.
- Legacy import/export, deterministic WMS assignments and job ownership, and playback at 1× and 60×. Repeat on the private PA2 corridor with the observed bin destinations. Record throughput, wait by rule, and minimum physical clearance separately.
