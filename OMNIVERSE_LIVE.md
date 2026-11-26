# v0.10.0 Live NVIDIA Omniverse Adapter

v0.10.0 makes Omniverse a live renderer for the Python warehouse DES. The Studio remains the source of truth for simulation state; Omniverse polls a read-only endpoint and moves picker prims in the same calibrated PA2 coordinate system used by the OpenUSD export.

## 1. Export/open the stage

You can now export directly from JSON **or GraphML**:

```powershell
python export_pa2_omniverse.py "C:\path\to\pa2_physical.json"
# or
python export_pa2_omniverse.py "C:\path\to\warehouse_graph.graphml"
```

Open `exports\PA2_Warehouse.usda` in an Omniverse/Kit application.

## 2. Start Warehouse Simulation Studio

From the v0.10.0 folder:

```powershell
python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000
```

Open Studio in the browser, configure PA2, then choose **LIVE SIMULATION → Start / Reset → Run**.

## 3. Start the Omniverse bridge

In the Omniverse **Script Editor**, open/run `omniverse_live_adapter.py` from this package. It automatically polls:

`http://127.0.0.1:8000/api/omniverse/state`

No session ID needs to be copied. The newest Studio live session becomes the active Omniverse session.

The bridge creates/updates:

- `/Warehouse/Actors/<picker>` — live picker capsules
- `/Warehouse/Routes/<picker>` — current/planned route curves
- Warehouse custom attributes for DES time and session ID

Status colors distinguish IDLE, ASSIGNED, TRAVELING and PICKING.

## Runtime ownership

Studio controls **Start, Pause, Step, Reset and simulation speed**. Omniverse is intentionally read-only in v0.10.0. Pausing Studio freezes the state consumed by Omniverse; resuming Studio continues motion.

## Troubleshooting

If the bridge prints `waiting ... 404`, click **Start / Reset** in Studio. If it cannot connect, confirm the Studio server is running on port 8000. If no actors appear, confirm the open stage has `/Warehouse` and was generated from v0.10.0 (the bridge can still create the Actors/Routes scopes if missing).
