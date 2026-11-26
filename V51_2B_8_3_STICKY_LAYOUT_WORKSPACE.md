# v51.2B.8.3 — Sticky Layout Workspace

The Spatial Master Builder keeps the right-side warehouse layout visible while the user scrolls through the left-side rule, evidence, aisle, and placement controls.

- Desktop: legend + layout canvas use `position: sticky` below the application navigation.
- The sticky workspace is constrained to the viewport and can scroll internally if required.
- Responsive layouts below 1100 px revert to normal stacked behavior.
- No spatial generation or WMS parsing logic is changed.
