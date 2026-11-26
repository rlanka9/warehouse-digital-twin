# v51.2B.8.9.11 — Carrier Grant Synchronization

Fixes the runtime failure:

`DES failed: No free forklift carrier found after resource grant`

## Root causes

1. The discrete forklift Resource capacity could be larger than the number of physical/visible forklift carrier objects.
2. A picker could release a forklift resource slot and immediately compete for another picking task before a waiting material-transport process bound the just-freed physical carrier.

## Changes

- Physical forklift/AMR carrier registry is now filled to the configured resource capacity.
- After a vehicle-backed picking task releases its vehicle slot, the worker yields at the same DES timestamp so waiting material transport requests can bind the released carrier first.
- Resource capacity and carrier identity remain synchronized across picking and post-drop material transport.

## Validation

- Added a regression where forklift capacity exceeds picking worker count.
- Added a regression for a one-forklift pick -> drop -> post-drop material transport race.
- Full suite: 262/262 passing.
