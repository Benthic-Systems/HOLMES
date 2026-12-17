# HOLMES Phase 1 - O1 calculator on the frozen example roster

Date: 2026-12-16 (owner decision date; the evidence run is stamped in UTC).
Status: IMPLEMENTED and GATED. Local-only; no remote, no push.

This document records what Phase 1 computes, the predeclared gate verdicts,
and the limits. It is not a performance claim of any kind.

## What Phase 1 is

A thin, deterministic, offline calculator that evaluates the single
objective O1 (expected damage per turn) for two declared 3-servant
compositions against four declared enemy scenarios, on the frozen example
roster, and proves the arithmetic and honesty logic with the predeclared
gate V1..V8. It consumes frozen Atlas static data only; it never fetches,
never touches a device, and never enters a measured window.

Objective: O1, single objective, no weighted sum - see
`docs/decisions/2026-12-16-o1-objective.md`.

## Frozen example roster

ATK/HP are in-game displayed values (Fou included), supplied by the owner and
recorded in the spec section 7. Class, attribute and deck are joined from
frozen Atlas NiceServant data.

| label | svtId | class | attribute | deck | ATK | HP |
|---|---|---|---|---|---|---|
| Nemo | 403700 | rider | sky | Q A A B B | 17,682 | 20,614 |
| Nemo Santa | 405300 | rider | sky | Q Q A A B | 14,411 | 18,929 |
| Nemo Noah | 405700 | rider | star | Q A A A B | 16,929 | 18,519 |
| Yamato Takeru | 105900 | saber | sky | Q A A B B | 19,095 | 20,379 |

Fields blocked at SAINTGRAPH gates or by a hard limit (NP level, skill
levels, Fou split, equipped CE ATK, bond) stay null with status U.

## Declared compositions and enemy scenarios

- `LOCKED-FRONT` = Nemo, Nemo Santa, Nemo Noah (the locked front line).
- `SWAP-TAKERU` = Nemo, Nemo Santa, Yamato Takeru (a declared O1 comparison;
  Takeru is back line in the locked party).
- `W3-LANCER`: enemy class lancer, attribute human (93000201 phase 1 wave 3
  enemy 9930800, frozen NiceQuest).
- `W3-BERSERKER`: enemy class berserker, attribute human (93000201 phase 1
  wave 3 enemy 701000, frozen NiceQuest).
- `XG-BERSERKER`: enemy class berserker, attribute sky (93000009 phase 1
  wave 1 enemy 700100, frozen NiceQuest).
- `UNKNOWN-ATTR-BERSERKER`: enemy class berserker, attribute UNKNOWN -
  carried as the 0.9/1.0/1.1 band (L-5), never guessed.

## O1 results (model expectations, not measurements)

Rounded to 3 decimals as emitted. The band is random 0.9/1.0/1.1 (and
attribute 0.9/1.0/1.1 when the enemy attribute is UNKNOWN). It is NOT a
confidence interval; L-5 passives alone are at least +/-40% worst case.

| composition @ scenario | mean | min | max | Buster-chain term |
|---|---|---|---|---|
| SWAP-TAKERU @ XG-BERSERKER | 33,402.770 | 30,101.589 | 36,703.952 | 390.956 |
| SWAP-TAKERU @ UNKNOWN-ATTR-BERSERKER | 33,402.770 | 27,130.526 | 40,335.251 | 390.956 |
| LOCKED-FRONT @ XG-BERSERKER | 30,554.135 | 27,517.695 | 33,590.575 | 189.736 |
| LOCKED-FRONT @ UNKNOWN-ATTR-BERSERKER | 30,554.135 | 24,784.899 | 36,930.658 | 189.736 |
| SWAP-TAKERU @ W3-BERSERKER | 30,101.589 | 27,130.526 | 33,072.652 | 390.956 |
| LOCKED-FRONT @ W3-BERSERKER | 28,534.202 | 25,699.756 | 31,368.649 | 189.736 |
| SWAP-TAKERU @ W3-LANCER | 21,011.893 | 18,949.799 | 23,073.987 | 390.956 |
| LOCKED-FRONT @ W3-LANCER | 14,361.969 | 12,944.746 | 15,779.192 | 189.736 |

Reading notes (descriptive only): against a Lancer the Saber card (Takeru)
gets the 2.0x knight triangle while Riders are 1.0x; against a Berserker the
Riders get 2.0x and the Saber 2.0x as well. The mean for XG-BERSERKER equals
the mean for the UNKNOWN-attribute scenario because every exact attribute
modifier there is 1.0 (sky/star vs sky) - the bands differ, the mean does
not. These numbers say nothing about FPS, frame time, gauge or A-vs-B.

## Validation gate V1..V8 (predeclared, constants hashed before the run)

Constants SHA-256 (written before the run): `812124954F67DBF28ED60BBE1616FD89387005DE243B793CE4F0F480A3AF7B39`

| gate | verdict | reproduced exactly |
|---|---|---|
| V1 | PASS | 93000002 wave 1 svtId 9930100 Saber Lv2 HP 1,007 |
| V2 | PASS | NP hit counts 3/4/5/8; funcTargetType enemy/enemyAll; NP1->NP5 9000->15000 (ST), 4500->7500 (AoE) |
| V3 | PASS | 143 starting-gauge CEs; 112/116 five-star MLB >=50%; base 23/143; modal MLB 50%; exactly two at 100% (9400340, 9405320) |
| V4 | PASS | ATK 12,000 thirds deck vs Saber: Rider 11,656; Archer 21,907; Lancer 6,246; Berserker 19,060 - zero divergence from facts.tsv |
| V5 | PASS | Noah NP1 wave-3: Berserker survives at best case 50,882.48 < 61,212; both Lancers die in every modelled case (worst 8,515.46 at the 0.5x lower bound > 2,316) |
| V6 | PASS | 93000009 afterClear=close (not repeatable), single wave, 209,245 HP |
| V7 | PASS | two separate CLI runs byte-identical (`0F7EBF49...3932B`); no RNG/time imports in the package |
| V8 | PASS | 8 probes, one per hard limit: L-1..L-7 UNKNOWN, L-8 FAIL, every value None |

Any divergence would have been a FAIL and STOP. The gate passed with zero
divergence.

## Phase 0 cross-check

NOT DONE against an independent external calculator: none is available
offline on this host, and installing or fetching one is out of scope for an
offline-only pass. The internal cross-check is V4: the engine reproduces the
frozen damage model's four published per-turn values exactly. The frozen
damage-model script (`compute_damage_model.py` in its evidence dir) was not
executed, to avoid writing into frozen evidence; its published results are
reproduced instead.

## Evidence

Evidence bundle (frozen inputs only; new dir, nothing written into frozen
dirs):
`E:\digitalis\part2\evidence\zerosail-rate-isolation\holmes-phase1-20261217T021555Z\`

| file | bytes | SHA-256 |
|---|---|---|
| gate-constants.json | 2,969 | 812124954F67DBF28ED60BBE1616FD89387005DE243B793CE4F0F480A3AF7B39 |
| inputs.csv | 4,188 | D929EC54AAF661DC473AC8BF476D7E47BE12A6B5C42E420B79A4B510F18E47EF |
| o1-results.json | 50,040 | 9F8C3719659C642D6FA722C4C3B22E33D1B8D7F29806857DB29933ACD722D955 |
| gate-results.json | 10,061 | ABA065167BE7D6901249A2AE5CB5F486802329CA72418322F5C0548F69F6BA26 |
| gate-summary.md | 2,160 | 3A6F457A603B642326BA00BC83E83AF478A923EC71F9F2E77C843DF0A4360237 |
| manifest.csv (self-excluded) | 451 | E7B165D51F2DA4DEEE5DE7ED35E21F31F76A7E807DF206AAA1589549D36AC99E |

`account_id_recorded: false`. Every frozen input's path/size/SHA-256 is in
`inputs.csv`; every pin was verified before use.

## Limitations / UNKNOWN

- All U-01..U-18 unknowns stay open; U fields are null, never guessed.
- O1 is a model expectation: no crits (L-3), no passives/support (L-5, at
  least +/-40%), no enemy defence/targeting (L-6), no CE ATK (U-10/L-8),
  expectation over a shuffled deck (L-4).
- The first-card addAtk is reproduced exactly as the frozen damage model
  computes it (folded into the first card only); full chain propagation is
  emitted only as a labelled, unvalidated sensitivity.
- Enemy scenarios are declared points; mixed-enemy waves are not aggregated
  into one number (no overkill/target-death model exists - L-6).
- The cycle-time band (21.2-26.7 s) was measured on a different party and is
  not used in O1 (damage per turn only).

## Next step

Phase 2 (general-roster search, CE scenarios, ranking) remains the spec
section 4.1-4.4 design and needs SAINTGRAPH G-A/G-B data plus CE handling,
which stay BLOCKED. Until then the useful increments are: (a) the owner's
review of the O1 definition and the declared band reading, (b) more frozen
example compositions, (c) a Phase 0 cross-check against an independent
calculator if one is ever available offline. No device work is implied.
