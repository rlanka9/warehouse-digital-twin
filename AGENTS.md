# Engineering instructions
- Preserve WMS-driven demand and spatial master/dynamic workload separation.
- Orchestrator owns job assignment; resource executor owns job lifecycle; traffic manager owns movement permissions.
- Use one authoritative policy model. Prove persistence from actual inputs through export/reload and applied runtime, not a simulated UI alone.
- Work on a feature branch. Do not change unrelated application behavior. Add a failing test before fixing a defect where feasible.
- Run `python tools/check.py fast` for traffic changes, or pass targeted test paths. Run integration for browser changes and full before merge. Do not claim a test passed unless it ran.
- Never commit customer files or overwrite user data. Use isolated temporary state. Do not silently skip failed tests.
- Central application version: studio/build_info.py. Preserve baseline during engineering changes. Use release.py for verified ZIPs; no manual renames.
- Current priority: reproduce traffic persistence against recovered PADC; diagnostics before parking. Right-of-way priority remains metadata, and headway is a segment-clearance approximation, not certified safety logic.
