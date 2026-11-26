# v0.18.6 — Simulation-Time Labels
Activity countdowns now explicitly use `sim sec`.
Playback speed changes how quickly simulation seconds pass on screen; it does not alter
the configured warehouse service duration. Example: 18 sim sec is about 18 wall sec at
1x, 0.9 wall sec at 20x, and 0.3 wall sec at 60x.
