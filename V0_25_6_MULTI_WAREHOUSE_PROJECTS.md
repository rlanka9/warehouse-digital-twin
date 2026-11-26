# v0.25.6 — Multi-Warehouse Projects + Designer Workflow

- Fixed undo/redo coverage for imported backgrounds, canvas sizing, scale calibration, smart path-segment insertion, object edits, and file/project operations.
- Added project container supporting multiple warehouses in one Studio.
- Each warehouse owns its own layout, travel graph, demand configuration, supply configuration, and simulation scenarios.
- Added warehouse add/duplicate/delete/switch controls.
- Added browser draft persistence and portable `.warehouse.json` project save/load.
- Background layout image is embedded in the project file so it survives save/load.
- Added Validate → Apply to Simulation workflow.
- Applying a warehouse packages layout + graph + demand + supply + scenarios as the active simulation configuration.
- Unified PA2 simulation consumes the active warehouse demand rate and picker count/speed as an initial integration step.
- Existing single-layout JSON files can still be imported and are wrapped into a project automatically.
