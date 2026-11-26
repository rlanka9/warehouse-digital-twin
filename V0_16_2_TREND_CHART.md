# v0.16.2 — Throughput Trend
Fixes the blank throughput chart. The old fixed Y mapping clipped normal PA2 throughput above the SVG viewport. The chart now auto-scales, samples every 30 simulated seconds, retains 60 points, displays axis values and elapsed hours, and resets cleanly.
