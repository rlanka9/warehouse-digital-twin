# v51.2B.8 — Spatial Rule Profile Onboarding

## Product intent
Make warehouse onboarding easy: ingest WMS spatial data, learn/confirm the company's bin-assignment convention once, then deterministically generate the standard warehouse structure and ask the user only about exceptions.

## New reusable asset: Spatial Rule Profile
A `warehouse-spatial-rule-profile-v1` contains:
- source/WMS scope
- location grammar (zone / aisle / position / level / optional suffix)
- zone interpretation
- position-to-rack-side rule
- drawing-label reconciliation policy
- deterministic generation policy
- exception rules and user classifications
- natural-language rule notes
- AI prompt context generated from the same structured profile

AI can use the prompt context for interpretation/reconciliation, but the confirmed structured fields are the source of truth for bulk parsing and geometry generation.

## Recommended onboarding flow
1. Upload WMS bin master.
2. Enter the company's warehouse-location rules in plain language, or load a previously confirmed company profile.
3. Propose a Spatial Rule Profile from WMS evidence + user rules.
4. Review grammar and exceptions.
5. Confirm & apply once.
6. Build standard zone/aisle structure deterministically.
7. Use the raw layout as physical evidence for zone/aisle placement.
8. Ask the user only to classify/place exceptions.
9. Generate aisle/rack modules and hand off to Designer.

## Exception policy
The engine detects structural outliers without hard-coding customer-specific meanings. For example, an isolated aisle number far outside a zone's normal aisle domain is flagged for review. The user can classify it as Partials, Staging, Floor Storage, Rack Storage, QA, Receiving, Shipping, Work Center, Logical Only, or Other and choose whether it needs layout placement.

## PADC validation (not hard-coded)
Against the supplied PADC LAGP dataset, a TE-style rule profile with `Zone + 2-digit Aisle + 2-digit Position + 2-digit Level + optional suffix`, odd Position = LEFT and even Position = RIGHT:
- parsed 24,494 of 24,495 locations deterministically
- preserved observed suffixes such as `A` and `T`
- identified aisle `W99` as an aisle-domain outlier requiring user classification
- identified `COFFINSTG` as a nonstandard location requiring user classification

This demonstrates the generic behavior: automate the normal, surface the exceptions, remember the user's decision.
