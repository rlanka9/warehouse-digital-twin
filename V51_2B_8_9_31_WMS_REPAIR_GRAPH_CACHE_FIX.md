# v51.2B.8.9.31 — WMS Repair Graph Cache Fix

Fixes Designer WMS Network Repair diagnostic loading failure: `graphCache is not defined`.

- Declares `graphCache` in Designer startup state.
- Keeps existing diagnostic and assisted-repair behavior unchanged.
- Adds regression coverage for the WMS diagnostic load path.
