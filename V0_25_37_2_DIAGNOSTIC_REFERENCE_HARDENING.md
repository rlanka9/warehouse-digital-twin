# v0.25.37.2 — Diagnostic Reference Hardening

Fixes the runtime `Cannot read properties of undefined (reading 'name')` failure in Network Diagnostics.

## Root cause
`nearestPrimaryConnection()` returns its matched route as `best.path`, while Pack and controlled-aisle diagnostic messages attempted to read `best.targetPath.name`. The missing property caused the inspector to abort while constructing issue details.

## Changes
- Use `best.path` consistently for nearest compatible route labels and diagnostic targets.
- Add safe fallbacks for unnamed paths and controls.
- Resolve compiled control references through either `id` or `control_id`.
- Convert unresolved controlled-aisle references into a visible `broken_reference` diagnostic issue rather than throwing or silently skipping it.
- Harden simulation-readiness warning and serialization paths for partial control summaries.
- Add regression checks for the exact `best.targetPath` runtime bug and unresolved control references.

## Validation
- JavaScript syntax check passes.
- Full Python regression suite passes: 180 tests.
