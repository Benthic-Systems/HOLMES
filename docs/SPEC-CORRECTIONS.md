# HOLMES specification corrections for O1 (dated addendum)

Date: 2026-12-17
Status: RECORDED CORRECTIONS to the external HOLMES specification and the
O1 decision record. The specification itself is NOT edited (see SC-7).
Nothing here changes the O1 objective, the validation gate V1-V8, or any
published number; no correction is a performance claim.

Gauge restated only, unchanged: confidence 10% (6-25), score 45/100,
canonical anim p90 [P1 protocol] 60.2 ms, target <= 33.3 ms.

## Why this file exists

The HOLMES specification is an external frozen report
(`zerosail-team-comp-calculator-spec-2026-12-16.md`, an external ZEROSAIL
research record; 34,363 B, SHA-256
`2EB3859743D48629EC9A00A0056CF622C2FCC1B284F422207FA2CA6EF409D382`).
Its hash is pinned inside the gate constants
(`GATE_CONSTANTS["spec_sha256"]`), so the spec cannot be edited in place
without invalidating that pin. Corrections are therefore recorded here, as
an addendum with dated IDs, and tests assert that this record still cites
the same pinned spec hash (`tests/test_spec_corrections.py`).

Earlier corrections already incorporated into the spec text (for example the
Berserker class-relation correction: Berserker DEALS 1.5 to standard classes
and TAKES 2.0 from standard attackers) are not repeated here.

## Corrections

| ID | correction | source | status |
|---|---|---|---|
| SC-1 | **L-2 refinement.** The spec's "npGain is NULL/absent" (section 2.2, under NiceServant) and "servant npGain is NULL in fetched records" (section 3.2 L-2) are true for the SERVANT record and for normal face cards, but incomplete: Atlas DOES expose `npGain` (plus `npDistribution`, `minNpNpGain`, `maxNpNpGain`) on the NOBLE PHANTASM entity (NiceTd / NiceTdReverse, `/nice/{region}/NP/{id}`). The hard limit L-2 for CARD-generated gauge STANDS: the per-normal-face-card base rate is genuinely absent from NiceServant and from raw mstSvtCard. Do not read this as a computable card charge rate. | zerosail-atlas-data-coverage-investigation-2026-12-16.md (29,898 B, `4E19DA19...B1D8`); L1-L3 report `EF7488AC...E6C5`; shared authority 2026-12-16 Atlas-contribution record | HARD LIMIT UNCHANGED; documentation refined |
| SC-2 | **L-5 / U-08 refinement.** The spec's "Enemy attribute is UNKNOWN for most nodes: carry 0.9/1.0/1.1" (section 3.2 L-5) and U-08 are too broad: enemy attribute IS exposed per-enemy in frozen NiceQuest data (`svt.attribute` on each enemy). The 0.9/1.0/1.1 band is carried ONLY when the attribute is genuinely absent (no frozen quest record, or a scenario declared UNKNOWN). L-5 remains a hard limit for PASSIVE/SUPPORT uncertainty (at least +/-40%). | zerosail-atlas-data-coverage-investigation-2026-12-16.md; L4-L6 report `37729C8D...36FE` | documentation correction; no computation change |
| SC-3 | **The Buster-chain term is an approximation, not the exact shuffle expectation.** O1 uses the frozen damage model's independent-position form `chain = CHAINBONUS_BUSTER_RATE/1000 * 3 * meanBusterATK * (B/15)^3`. Drawing three cards without replacement, the exact probability is `B(B-1)(B-2)/(15*14*13)`, and the expected sum of the three Buster ATKs is exactly `3*meanBusterATK` (each Buster card is equally likely at each position). For a thirds deck (B=5): exact 0.021978 vs approximation 0.037037 - the approximation OVERESTIMATES. The primary arithmetic is unchanged because V4 pins the frozen model's published values; no ranking changes and no exact variant is adopted. | frozen damage model `zerosail-damage-model-ideal-window-2026-12-16.md` (`4AB00563...DBE34`); holmes/damage.py chain_term; tests/test_damage.py | DECLARED APPROXIMATION (encoded in tests) |
| SC-4 | **The first-card sensitivity is approximate.** `first_card_bonus_sensitivity` uses `E[ATK] * E[addAtk]` for all three positions, but at the first position `E[ATK*addAtk]` differs from the product of means (only Buster position 1 has a nonzero addAtk: 500 in frozen NiceCard). It is labelled unvalidated and is never used for ranking. | holmes/damage.py; frozen NiceCard (class-system evidence dir) | DESCRIPTIVE ONLY |
| SC-5 | **Tie-break ID system reporting (partially resolved).** Spec 4.4 requires a deterministic tie-break by svtId / collectionNo ascending AND recording which ID system was used, because G-H (collectionNo vs svtId) is UNKNOWN. `objective.rank` orders by the svtId tuple ascending (unchanged), and the ranking output now DECLARES the implemented policy (`objective.ranking_policy`: id_system `svtId`, direction `ascending`, status IMPLEMENTED) plus an explicit UNRESOLVED entry for the in-game list ID system and sort direction (G-H). svtId and collectionNo are still never equated. | spec 4.4; SAINTGRAPH redesign G-H; holmes/objective.py; holmes/cli.py | PARTIALLY RESOLVED (reporting only); G-H remains UNRESOLVED |
| SC-6 | **Verdict semantics.** A CompositionResult verdict of `PASS` means the O1 arithmetic completed on known declared inputs - it is NOT a validated prediction, a gate pass, or a performance claim. `UNKNOWN` means a required static field was absent and no number is emitted. | holmes/objective.py; spec 4.4 item 4 | DOCUMENTED CLARIFICATION |
| SC-7 | **The spec is not edited in place.** Any future correction is appended here with a new ID and date; the frozen spec report keeps its recorded bytes and hash. | this record; GATE_CONSTANTS["spec_sha256"] | RULE |

## Ambiguities that cannot be resolved offline (recorded, not guessed)

- G-H: which ID system the in-game sort uses (collectionNo vs svtId) and its
  direction - needs a predeclared SAINTGRAPH discovery step.
- U-10: whether an equipped CE's ATK is inside `servantAtk` - no fetched
  document defines it; carried as an explicit labelled assumption.
- U-12: portability of the cycle-time band to the locked party.
- Whether the frozen model's independent-position chain approximation should
  ever be superseded by an exact expectation - an owner decision; it would
  break V4's pinned values unless V4 is re-pinned with independent
  validation, so it is NOT changed here.

No performance, FPS, stable-30, gauge, promotion, counted-verdict or A-vs-B
claim is made by this record.
