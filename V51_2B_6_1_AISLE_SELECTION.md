# v51.2B.6.1 — Explicit WMS Aisle Selection

The Parametric Aisle Module Builder now starts from the lowest detected WMS aisle and lets the user explicitly select which aisle to build.

- Aisles are sorted numerically.
- The lowest aisle is selected by default.
- In INDIVIDUAL mode, the selected WMS aisle maps to one physical aisle module.
- In PAIRED_FACES mode, selecting either rack-face aisle selects the shared physical aisle module and clearly shows the paired WMS aisle values.
- The user places only the selected module; no implicit progression to the next aisle occurs.
