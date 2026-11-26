# v0.25.33 — Network Diagnostics Overlay

Adds actionable travel-network diagnostics to the Layout Designer.

- **Show Network Diagnostics** fades the primary healthy network and highlights disconnected path sections.
- Pack/Drop is highlighted when it is outside the primary rack-serving component.
- Controlled aisles with no compatible path are highlighted.
- **Next Network Issue** cycles through disconnected components, Pack/Drop, and invalid controlled aisles and zooms to each issue.
- Diagnostic status shows primary rack-access coverage and actionable issue count.
- Diagnostics are visual only; they do not mutate layout geometry or weaken routing validation.
