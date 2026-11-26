# v51.2B.8.9.23 — Workload Import deepcopy Fix

Fixes `Import failed: name 'deepcopy' is not defined` in the reconciled WMS workload import endpoint.

- Adds `from copy import deepcopy` to `studio/app.py`.
- Adds a regression check confirming the import path has `deepcopy` available.
- No workflow or schema changes.
