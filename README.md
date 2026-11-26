# Unified Warehouse Digital Twin — Product Navigation

The merged application now exposes a single product navigation model:

- **Studio** — `/`
- **Design** — `/designer`
- **Simulate** — `/simulation`
- **Replay** — `/replay`
- **Experiments** — `/experiments`
- **Data / SAP** — `/data`
- **Analytics** — `/analytics`

A shared navigation bar is injected across all Studio pages. Earlier prototype URLs such as `/travel-path-designer`, `/network-simulation`, `/experiment-studio`, `/unified-studio`, `/padc`, and `/pa2-operational` remain available as compatibility aliases.

Start the application with `python run_studio.py` and open `http://127.0.0.1:8000/`.

---

# Warehouse DES v0.3.1 — Flexible Process Modeling

This release advances the framework toward an AnyLogic-style warehouse simulation product.

## New in v0.3.1

### 1. Branching
Use `decision` steps with `if_true` and `if_false`.

```yaml
- id: exception_check
  type: decision
  attribute: has_exception
  operator: "=="
  value: true
  if_true: exception_delay
  if_false: pack
```

### 2. Loops / collections
Use `foreach` to iterate over pick stops or other entity collections.

```yaml
- id: next_stop
  type: foreach
  items: "$pick_stops"
  item_attribute: current_pick_stop
  body: do_pick_line
  after: release_picker
```

### 3. Reusable subprocesses
A process can call another YAML process:

```yaml
- id: do_pick_line
  type: subprocess
  process: pick_line.yaml
```

This lets receiving, picking, packing, replenishment, exception handling, etc. become reusable building blocks.

### 4. Strategy registry
Behavioral algorithms are now registered independently of the DES/process engine.

Built-ins:
- `fixed_distance`
- `distance_table`
- `as_listed`
- `reverse`
- `fifo`

This is the extension point for:
- PA2 graph routing
- nearest-neighbor / 2-opt pick tours
- zone picking
- wave picking
- priority dispatch
- slotting policies

### Run the flexible model

```powershell
python -m pip install -r requirements.txt

python run_scenario.py `
  --scenario config\scenarios\flexible_baseline.yaml `
  --output results\flexible_baseline
```

The sample model simulates each order with three pick stops, using a reusable `pick_line.yaml` subprocess and optional exception branch.

## Recommended next increment: v0.3.2

Add warehouse strategy plug-ins that actually alter entity behavior:
1. Pick-sequence strategy applied to `pick_stops`.
2. Graph-routing strategy interface with node-to-node travel.
3. PA2 graph adapter using the existing compressed aisle/zone backbone.
4. Scenario-configurable strategies:
   `picking.strategy`, `routing.strategy`, `dispatch.strategy`.
5. Compare strategies through the experiment runner.

That moves the framework from configurable process flow into configurable warehouse operating policy.


## v0.7.2 live viewer correction
- Default camera follows the currently traveling picker.
- Browser tweening makes motion continuous between DES snapshots.
- Active-route bounds use robust outlier rejection.
- Degenerate PA2 coordinates automatically switch to a schematic motion view instead of collapsing workers into one pixel.
- Live footer shows moving worker count and active camera mode.


## v0.8.1 warehouse route network

v0.8.1 adds a derived warehouse walk-geometry layer on top of the existing physical graph. Bin coordinates and zone/aisle metadata are grouped into aisle centerlines. Picker animation is projected to aisle centerlines, inferred cross-aisles, and shipping anchors rather than drawing abstract graph hops.

Key additions:
- Derived aisle-centerline topology from WMS/physical-twin bin metadata.
- Bin-face access points and aisle-constrained travel polylines.
- Inferred cross-aisle traversal between aisles.
- Multi-stop planned pick-tour overlays plus highlighted current travel leg.
- Live warehouse floor rendering with aisle/rack bands and shipping anchor.
- Underlying DES graph, congestion, distance, and KPI calculations remain authoritative.

**Fidelity note:** cross-aisle geometry is inferred from available bin coordinates. It is intentionally labeled `DERIVED` until a floor plan/CAD/verified aisle network is supplied.

## v0.9.0 — PA2 Floor Geometry Pipeline

This release fixes a live-view integration issue where the DES could be connected to the PA2 physical graph while the browser still rendered the synthetic picker-home fallback at simulation time 0.

Changes:
- floor geometry is now a first-class live snapshot payload with independent bounds;
- PA2 floor rendering no longer depends on active/moving picker coordinates;
- the Live Simulation tab defaults to **PA2 floor overview / Full warehouse**;
- the UI reports **Floor Geometry: LOADED** or **FALLBACK** with aisle/zone/rack/cross-aisle/service-area counts;
- physical-twin validation also reports floor-geometry readiness;
- derived geometry remains explicitly labeled **DERIVED** until verified against a floor plan/CAD source.

Acceptance check: after selecting the PA2 graph and starting Live Simulation, the floor status must read `LOADED`. If it reads `FALLBACK`, do not trust the visual layout; verify the selected graph/path and node metadata.

## v0.10.0 — Live Omniverse bridge

- Read-only `/api/omniverse/state` endpoint exposes the active DES session.
- `omniverse_live_adapter.py` runs inside Omniverse/Kit and moves picker prims/routes live.
- Exported USD stage includes `/Warehouse/Actors` and `/Warehouse/Routes` scopes.
- `load_network()` now accepts `.graphml` directly (requires `networkx`).
- Studio remains simulation controller; Omniverse is the 3D renderer.

See `OMNIVERSE_LIVE.md` for setup.

## V0.3 Stage 1 performance baseline

This build adds behavior-preserving DES performance improvements: static physical path caching, precomputed bin-level lookups, deque-based resource/waiter queues, corrected per-request resource busy-time accounting, cached process strategies, and configurable runtime logging levels. See `V0_3_STAGE1_PERFORMANCE.md` and `PROFILE_STAGE1.md`.

## v0.4 Stage 2 — Motion Fidelity

The physical-network DES now supports run-based acceleration/deceleration, corner speeds, loaded-vs-empty forklift speeds, and physics-based vertical mast handling. See `V0_4_STAGE2_MOTION_FIDELITY.md`.

## v51.2B.6.2 — Aisle-first mixed-storage layout building
The Spatial Master aisle builder no longer requires Storage Type selection. It builds a selected WMS aisle from all bins in that aisle and exposes mixed storage-type composition afterward for physical profile assignment.

## v51.2B.6.4 — Raw Layout Aisle Evidence
The Spatial Master Builder can now analyze printed aisle labels from the raw warehouse drawing, reconcile them with WMS aisle IDs, scope detection to a drawing region, and preserve confirmed drawing evidence with aisle placement.

## v51.2B.7.2 — Zone-Scoped Aisle Domains
Each zone now owns its exact WMS aisle set and independent drawing evidence. Sparse aisle IDs are preserved; no min/max range expansion is used. See `V51_2B_7_2_ZONE_SCOPED_AISLE_DOMAINS.md`.

## v51.2B.8.9.12 — SAP WM ↔ Spatial Reconciliation
Designer can now import SAP WM TO/LTAP extracts and compare every WMS source/destination bin against the currently loaded Spatial/Designer bin master. Exact WMS bin identity is authoritative; storage-type mismatches are warnings, 9xx interim destinations are classified separately, and only true source-bin misses are reported as unresolved.

## v51.2B.8.9.13 — Data / SAP Real WMS Input

Real SAP WM workload selection and AI-assisted WMS↔Spatial reconciliation now live on the Data / SAP page. Generated and real demand can be selected independently; reconciled real workloads feed the DES using actual resolved Spatial access nodes. See `V51_2B_8_9_13_DATA_SAP_REAL_WMS_INPUT.md`.
