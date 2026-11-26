# v51.2B.8.9.61 — Customer Traffic Policy Engine

- Adds first-class Designer Traffic Policies independent from travel geometry.
- Global minimum forklift separation in meters, default junction stop duration, approach speed, and right-of-way metadata.
- Adds visible yellow Stop/Yield traffic control points directly on the Designer map.
- Traffic control points compile to the nearest executable graph node and flow into the physical runtime.
- Runtime enforces mandatory stop/yield dwell and approach-speed caps.
- Runtime enforces configurable path-based forklift headway by retaining physical segment clearance behind the lead vehicle.
- Existing aisle ownership, segment reservations and junction reservations remain built-in safety policies.
- Adds policy events and policy wait telemetry for analytics and future scenario comparison.
