# v51.2B.8.9.5 — Server-Side Designer Handoff

## Problem
Large Spatial Master compiled projects can exceed browser localStorage quota because they include the background layout plus thousands of WMS bins.

## Change
- `Build / Open Designer Project` no longer writes the compiled project to `localStorage`.
- Spatial Master POSTs the source data to `/api/spatial-master/designer-project/handoff`.
- The FastAPI server compiles and stages the native Designer project in memory.
- The browser receives only a small one-time token.
- Designer opens with `?spatial_token=<token>` and retrieves the staged project from the server.
- Handoff tokens are one-time and the server keeps at most 8 pending projects.
- Portable `Download Designer Project File` behavior is unchanged.
- If browser `Save Draft` cannot store a large project, Designer now reports that and directs the user to `Save Project File`.

## Result
The direct Spatial Master → Designer workflow is no longer constrained by browser Web Storage quota.
