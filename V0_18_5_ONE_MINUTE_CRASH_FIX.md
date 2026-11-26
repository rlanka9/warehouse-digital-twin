# v0.18.5 — One-Minute Crash Fix

Root cause of the repeatable ~1-minute stop was identified.

`isBinPoint()` attempted to call `binDepthY()`, but that function does not exist.
The actual geometry function is `pickDepth()`.

The error only occurs when the first resource reaches its bin, explaining why:
- Run starts normally,
- resources travel normally,
- then the browser simulation freezes around the first bin arrival.

Fix:
`binDepthY(a,o.bin)` -> `pickDepth(a,o.bin)[1]`

The v0.18.3 watchdog was removed because it was masking runtime errors rather than
solving this geometry bug. Normal v0.16/v0.17 event-loop behavior is retained.
