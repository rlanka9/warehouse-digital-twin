# v51.2B.8.9.53 — Authoritative Bin Mapping Validation

The Designer Bin Validator now distinguishes spatial-bin integrity from authoritative WMS/SAP-to-spatial mapping fidelity.

Key changes:
- `WMS/SAP Mapped` counts bins carrying authoritative WMS/SAP identity metadata, independent of whether the business name differs from the generated name.
- `Validated` counts authoritative mappings actually audited.
- Separate counts for Valid, Transformed, Suspicious, Mismatch, and Unmapped.
- Missing physical aisle/access/routing attachment is classified as `UNMAPPED`; identity conflicts and duplicate/shared mappings are `MISMATCH`.
- CSV import retains unmatched rows so the validator can report them as `UNMAPPED` instead of losing them after import.
- Exact bin search auto-selects and highlights the physical mapping chain.
- Validation report schema is `designer-bin-validation-v2`.
- Apply-to-Simulation remains blocked by MISMATCH or UNMAPPED mappings.
