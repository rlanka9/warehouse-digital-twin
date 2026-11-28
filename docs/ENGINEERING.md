# C0 — Product engineering foundation
Application baseline: v51.2B.8.9.62.2.1. This is a development repository bootstrap, not a new application release.

## Windows local setup
Extract repository into a new folder, not over an existing installation. Review files for proprietary content before pushing to a private repository. Install Git, Python 3.13, Node 22 and Chrome or Chromium (available on PATH). Then:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python tools/check.py fast
python tools/check.py integration
python tools/check.py full
python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000 --reload
```
On Windows the existing browser test searches PATH for `chromium` or `google-chrome`; use the executable name `chrome` if necessary (supported by the bootstrap's test adjustment), and ensure its directory is on PATH. Reload the browser for static HTML/JS edits. Stop the development server with Ctrl+C. Use a separate WDT_DATA_DIR for development if needed.

## Git workflow
Create an empty private GitHub repository. Locally run `git init -b main`, `git add .`, `git status`, `git commit -m "Bootstrap C0 from validated baseline"`, `git remote add origin <private repository URL>`, `git push -u origin main`. Never add private fixtures. Require the regression check on main via branch protection. Work on branches such as `fix/traffic-policy-persistence`. The included GitHub Actions definitions are ready for configuration; their hosted execution has not been verified here.

## Test layers
- `python tools/check.py fast`: selected traffic components; specify file paths to target other modules.
- `python tools/check.py integration`: Designer Chromium tests on a local Studio HTTP origin. They exercise a two-warehouse project that exceeds Chromium's actual browser-storage quota, server read-back, real downloads, legacy migration, conflicts, and DES initialization.
- `python tools/check.py full`: entire existing suite, isolated from user state. Any skip or failure fails the gate.
- `python release.py --version v51.2B.8.9.62.2.1 --out dist --min-tests 396`: verified release archive, central/API version, JS syntax, regression and checksums. Use actual new version when releasing a feature.

## PA2/PADC gate
The permanent private reference directory is `C:\Development\PrivateFixtures`. The verified fixture is `Warehouse_Spatial_Designer_Project.warehouse.json`. It is a native Designer project with one warehouse named `Warehouse`, ID `wh_spatial_warehouse`, 24,494 bins, and enabled STOP point `tcp_p2re6h`. Identify later fixture revisions by their contents. Keep the original private and immutable.

Run the actual PADC regression for relevant integration and operational acceptance work. Configure the following in a PowerShell session with Chrome on PATH.

```powershell
$env:WDT_RECOVERED_PADC_PROJECT = 'C:\Development\PrivateFixtures\Warehouse_Spatial_Designer_Project.warehouse.json'
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe tools/check.py integration
```

On Windows, the integration and full runners discover the documented reference automatically when the file is present and no override is set. The browser test copies the fixture into a temporary directory and uses an isolated SQLite store and runtime. A separate test saves and recovers the actual project in successive backend processes. The browser test verifies persistence of 2 m / 4 s / 2 mph, project export and reimport, control-point counts, node mapping, and STOP marker visibility. The normal orchestrator and resource executor run a generated job to a real PADC bin and record the approach, stop, congestion wait, and segment-clearance times. The test reapplies with STOP disabled and repeats the job to verify removal. A blocked application, rejected STOP, or missing marker fails the gate. Keep the reference outside Git and release packages. A synthetic test or a shared CI run without the private fixture does not satisfy PADC acceptance.

### Parking authoring and forklift destinations

For normal parking setup, open **Resource Parking**, choose **Draw zone**, then choose **Connect to path** and click a highlighted travel junction or endpoint. One connection applies to the whole zone. Designer previews the generated bays and reports executable capacity and entrance errors. The project saves the zone and path anchor. Export and Apply recompile stable bay IDs and physical connectors from that configuration. **Parking Wizard** and **Place position** remain available for custom or dedicated bays.

Automatic layout fits straight bays within 15 ft of the shared junction, using the selected resource profile and checking modeled racks, walls and travel paths. If the parking area needs a longer approach, author a travel path up to the entrance before connecting the zone. A zone with connected geometry and no physical profile can show a layout preview, but its bays need a compatible profile to execute.

For a longer approach, use **Draw forklift access path** under **Resource Parking**. Click the zone outline, click the existing forklift path where the access should join, and press **Enter**. Designer saves the new path and its junction together. Select the zone and use **Connect to path** on the new endpoint beside the zone.

Open **Resource Parking** in Designer and choose **Draw zone**, then drag a rectangle on the layout. You can also place a single bay, or preview and commit a row of bays with the Parking Wizard. Designer stores `layout.parking_zones` and `layout.parking_positions` with the active warehouse in the existing revisioned SQLite project. Legacy projects can omit both arrays. Parking uses feet and clockwise canvas orientation in degrees. The bay coordinates identify its center. A zone uses its upper-left corner, width, and height. Select a bay on the canvas or in the object list to edit it, assign its zone, adjust clearance, set allowed resource types, or attach it to an existing travel node. An optional dedicated resource ID is authored metadata.

Use **Validate parking** to check access, overlapping clearances, zone membership and capacity. A bay can point to an explicit node ID or an authored access coordinate. Coordinate matching requires an eligible node within 5 ft and flags near ties (0.05 ft). The default bay-to-node limit is 15 ft and extends to half the bay length plus clearance for long bays. A connected bay needs round-trip access within the principal traversable component for each of its resource types. The compiler excludes disabled, invalid, and disconnected bays. A multi-type bay contributes to each of its supported types, so those capacities cannot be added to obtain total capacity.

Exported Designer JSON includes the authored entities and the derived parking report for the active warehouse. The backend recomputes the report when compiling the applied runtime package. Each compiled bay has a terminal travel node named `PARKING::<bay ID>` at its authored center and a bidirectional connector to its access junction. Multiple bays may use one junction. The compiled count describes topology. The executable count also checks the operating envelope from **Physical resource profiles**, bay clearance, orientation and access geometry.

An executable bay needs a straight approach along its authored length axis and enough connector distance for the vehicle envelope to clear the bay. Validate parking reports known intersections with other bays, separate approaches, modeled racks or walls, and travel paths outside the access junction. Live traffic reserves the shared access junction and the physical connector. Direct connections to controlled aisles, rack access, and active following sections require a modeled handoff that this build does not support. The floor drawing is a visual reference. The model validates its authored geometry and does not certify steering clearance or general two-dimensional collisions.

In **Resource Parking**, choose **Stay at last eligible location** or **Return to assigned home bay**. Save and apply the warehouse. Startup and reset assign compatible bays before WMS release, with dedicated IDs taking precedence. Assignments remain stable for the run. A shortage or invalid setup is reported in Designer and Simulation. Unallocated resources keep the existing dispatch initialization and have no parking occupancy. A resource with a queued WMS assignment keeps that assignment. Once an idle resource starts a return, it finishes parking before accepting another assignment. An explicitly flagged `no_blocking` runtime node requires an eligible departure or home. The runtime surfaces an error if it cannot move a resource from that location.

Simulation shows bay occupancy, the selected resource’s home, and the active parking destination or traffic wait. Export **Parking diagnostics** to inspect the DES lifecycle events, allocation, wait time, and distances. Parking returns count as empty repositioning and are tracked separately from productive travel and WMS throughput. Occupancy is rebuilt on each reset and stays out of the saved project. The private PA2 regressions cover both legacy parking authoring and physical startup, departure, workload execution and return on disposable fixture copies.

Simulation projects timestamped DES worker status and job events into one playback state for the canvas, Resources panel, and inspector. A dashed outline indicates stale position telemetry. Playback clamps movement to the granted edge interval and holds the last valid position during gaps. Resource diagnostics include the playback timestamp, packet sequence, event cursor, telemetry age, stale sample fraction, and per-worker status comparisons.

The Resource Executor emits an `operational_destination` object on `TRAVEL_BEGIN`. It identifies the logical destination and the final runtime node and coordinates (feet). Live worker snapshots retain it through aisle, segment and junction waits, headway clearance, STOP dwell, and service at the destination. `immediate_navigation_node_id` identifies the active edge endpoint or current wait node. Completion and release clear the destination. Compact and Detailed playback labels project the destination from the authoritative timeline. The inspector displays the navigation node and traffic wait details separately. Minimal mode shows the short resource ID and status color.

## Warehouse project persistence

Studio stores complete native Designer projects in `<WDT_DATA_DIR>/warehouse_projects.sqlite3`. The existing `WAREHOUSE_TWIN_DATA_DIR` alias and default `~/WarehouseDigitalTwinData` also apply. Keep using the same data directory after upgrades. Back it up with the application stopped, or use a SQLite-consistent backup. Exports remain portable `.warehouse.json` files.

The Designer project library uses `GET /api/designer/projects` to list saved projects and `GET /api/designer/project?project_id=…` to load one. `PUT /api/designer/project` accepts the complete project and an `expected_revision` (zero for a new project). Each successful SQLite transaction increments the revision and stores a UTC modification timestamp and UTF-8 payload size. The transaction checks the expected revision under the write lock. A stale save returns HTTP 409. The library retains the current revision of each project. Keep exports or backups for point-in-time recovery.

Designer autosave queues recent edits and reports Saved after the server revision is confirmed by a separate read-back. The persisted diagnostic policy comes from that read-back. The selected project ID is carried in the URL and optionally remembered in browser storage. The full portfolio, including all warehouse layouts, stays on the server. WMS workload and live simulation state continue to use their existing paths.

### Migration and recovery

1. Open Designer on the same origin and browser profile used by the old build. Choose **Server Projects**, select **Primary draft** under the browser-copy selector, and choose **Migrate to Server**. The last nonempty and rejected copies are also available for deliberate recovery. A rejected copy may be incomplete, so inspect it before use.
2. Verify **Saved to server**, the project revision in Traffic Policy Diagnostics, and that the project reopens from **Server Projects** after a refresh. The migration retains the browser copies. If the project already exists on the server, migration leaves it in place.
3. If browser storage never accepted the latest draft, import a disposable copy of the most recent `.warehouse.json` file and recreate any missing edits. Import retains existing project and warehouse IDs. If the ID is already present, Designer requires confirmation before replacing the observed server revision.
4. On a conflict, use **Save Project File** to preserve current edits, then reopen the latest server project and reconcile the differences. For failed writes, keep the tab open and use **Save to Server** after checking data-directory permissions or disk space. Portable exports also work while the server write is unavailable.

### Size investigation

The old primary draft and last-nonempty recovery key could store two full copies of the same serialized portfolio. An integrity rejection could allocate a third full copy. Designer wrote and read these keys, and Data / SAP read the primary draft as a fallback. The new implementation only reads these keys for explicit migration. Data / SAP uses the existing server spatial context and applied runtime fallback.

The deterministic browser test embeds a 5 MiB source image in a layout. Base64 makes the image value about 6.67 MiB before other project fields. Chromium rejects a primary-size storage probe on the actual test origin, while SQLite persists the same full project. In real portfolios, embedded image data, materialized rack/bin mappings, and serialized travel graphs can each contribute substantially. The recovered PA2/PADC project must be measured privately to establish its actual component sizes.

## Traffic control points

Place a point near a travel intersection in Designer. Automatic mapping considers travel intersections and aisle mouths within 5 ft of the authored position. Candidates within 0.05 ft of the same distance are ambiguous. An explicit node ID resolves ambiguity only if the node is eligible and within range. A valid node must have an incoming vehicle-compatible edge in the executable network. Conflicting enabled points sharing an ID or a mapped node are all excluded. Apply the warehouse to see mapping results, including disabled and rejected points, in Traffic Policy Diagnostics.

Simulation draws only points initialized by the Traffic Manager, at the resolved runtime nodes. Use **Show traffic controls** to toggle the layer, and select a marker to compare authored and runtime coordinates and see activations and completed dwell at the playback time. The stale indicator compares the live warehouse and authored configuration with the accepted package and saved project. Designer receives rendered counts while a matching Simulation view publishes them. A missing count indicates that the corresponding source has not been observed.

Each positive-length approach traversal uses the configured cap, including when the motion planner supplied the initial duration. STOP dwell begins on arrival and holds the existing arrival reservations. Traversing the node again creates another activation and, when configured, another stop. Starting a route at the point or crossing a zero-length graph connector creates no arrival stop. Zero stop duration produces no dwell, and zero approach speed removes the point's cap. YIELD uses the normal reservation rules. Right-of-way values remain metadata. Headway remains a segment-clearance approximation.

## Resource playback

The Simulation page seeds resource markers from the initial DES snapshot and updates their poses from timestamped edge grants. A missed snapshot row or invalid movement update leaves the last valid marker in place and marks its telemetry stale. A successful reset replaces the resource roster. The event cursor can replay a lost response without changing the requested simulation time. The server caps the playback buffer at processed DES time when the event budget is exhausted.

Resource labels default to **Compact**, with the short ID, status, and destination. Use **Minimal** for IDs and resource colors or **Detailed** to include the assigned job and full resource ID. The canvas simplifies labels at low zoom and suppresses overlapping labels while keeping resource positions unchanged. Select a resource in the sidebar when markers share a location. **Resource Rendering Diagnostics** reports browser roster and marker counts, occlusion, stale telemetry, rejected updates, frame rate, polling latency, and label update frequency. Export captures the current report and a bounded history.

The private playback regression uses six forklifts and generated WMS-shaped work for actual PA2/PADC bin locations. It records a six-second 5× browser sample and exercises 1× and 10×, pause, resume, zoom, pan and reset. Edge interpolation follows DES start and end timestamps. The browser applies no additional acceleration or collision model.

## Backlog
P0: reproduce/fix policy persistence, capture entered/committed/persisted/exported/applied stages.
P1: evaluate additional idle parking strategies and multi-segment maneuver geometry.
P2: traffic policy validation and operational rule enforcement, wait/deadlock telemetry.
P3: scenario comparison, process modeling, live RTLS/WMS, closed-loop WES.
