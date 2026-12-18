Design status: the objective is DECIDED - O1 (expected damage per turn),
single objective, no weighted sum - and Phase 1 is implemented and gated on
the frozen example roster.

- Specification: the ZEROSAIL team-comp calculator specification
  (`zerosail-team-comp-calculator-spec-2026-12-16.md`, an external research
  record; 34,363 B, SHA-256 2EB3859743D48629EC9A00A0056CF622C2FCC1B284F422207FA2CA6EF409D382).
- Dated specification corrections (the spec is not edited in place):
  docs/SPEC-CORRECTIONS.md.
- Objective decision: docs/decisions/2026-12-16-o1-objective.md.
- Phase 1 record (results, V1-V8, evidence hashes, limits): docs/PHASE1-O1.md.

Still pending design: the MEUNIERE output form (spec section 5.2 - not
decided), the general-roster search (Phase 2), and CE handling. SAINTGRAPH
gates G-A/G-B and CE identity handling remain BLOCKED and are never treated
as passed.

Hard rules: OFFLINE only, planner not driver, emit bounds not false
precision, validation gate V1..V8 must pass with zero divergence or STOP,
no performance/FPS/stable-30/gauge/A-vs-B claim, gauge restated only.
