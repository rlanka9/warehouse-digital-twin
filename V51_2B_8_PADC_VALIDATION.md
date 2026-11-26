# v51.2B.8 PADC Rule-Profile Validation

Validation input: supplied `LAGP(1).XLSX` (used only for validation; not bundled in this project package).

Confirmed TE/PADC rule used for validation:
- grammar: Zone + 2-digit Aisle + 2-digit Position + 2-digit Level + optional suffix
- odd Position = LEFT
- even Position = RIGHT
- special/nonstandard location groups are exceptions requiring user classification rather than forced rack geometry

Results:
- WMS rows: 24,495
- deterministically parsed by confirmed rule: 24,494
- unresolved/nonstandard: 1 (`COFFINSTG`)
- observed optional suffixes include `A` and `T`
- generic aisle-domain outlier detection flagged `W99` (483 locations) for user classification
- no meaning such as "Partials" is hard-coded; that meaning is stored only after user confirmation in the Spatial Rule Profile

Example:
`E010203` -> Zone E / Aisle 01 / Position 02 / Level 03 / RIGHT rack face.
