# v51.2B.8.9.38 — Simulation startup / WMS viewer DOM-order fix

Fixes a regression introduced with the imported WMS workload viewer in v51.2B.8.9.37.

## Symptom
The Simulation page remained at `Loading applied warehouse…` and metrics stayed at zero.

## Root cause
The main inline JavaScript executed before the WMS workload modal markup (which was appended after the script) had been parsed. Viewer event handlers were attached synchronously to modal controls, causing a null-element JavaScript exception before `load()` could execute.

## Fix
Viewer-specific event binding is now deferred until `DOMContentLoaded`. Core simulation startup still executes immediately, so `/api/designer/runtime/applied` loads and the DES initializes normally. The workload viewer remains read-only and additive.
