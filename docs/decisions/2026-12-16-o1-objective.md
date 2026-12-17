# Decision record: objective O1 (expected damage per turn)

Date: 2026-12-16 (UTC recorded in the Phase 1 evidence manifest)
Status: DECIDED by the owner; implemented in HOLMES Phase 1.
Source: the owner replied "o1" to the objective candidates O1-O5 of the
team-comp calculator spec section 4.2.

## Decision

HOLMES uses **O1 - expected damage per turn** as its single objective,
computed from the frozen damage model's terms plus the class, attribute and
card terms, with the random modifier and (when the enemy attribute is
UNKNOWN) the attribute modifier emitted as **bands**.

- Single objective only. **No weighted sum is adopted** and none may be
  introduced unless the owner explicitly declares one later; the config
  validator and `holmes.objective.check_objective` refuse weights and any
  other objective id.
- The objective decision is recorded **before** any ranking, and is never
  retuned after seeing results.

## Exact definition as implemented

For a 3-servant front-line party with a 15-card deck and a declared enemy
scenario (class, attribute or UNKNOWN):

```
main(random, attrValue) =
    (1/15) * sum over the 15 cards c
             sum over positions p in {1,2,3}
        ATK(c) * (addAtk(c,p) + adjustAtk(c,p))/1000
               * classAttackRate(class(c))/1000
               * classRelation(class(c), enemyClass)/1000
               * ( attributeRelation(attribute(c), enemyAttribute)   if known
                   else attrValue )                                   (band)
               * random * 0.23

chain term = 0.2 * 3 * meanBusterATK * (busterCards/15)^3

O1 mean = main(1.0, 1.0) + chain
O1 min  = main(0.9, 0.9) + chain
O1 max  = main(1.1, 1.1) + chain
```

with attribute exact when the enemy attribute is known (frozen quest data)
and the 0.9/1.0/1.1 band when it is UNKNOWN (never guessed).

Declared assumptions (all labelled, none silent): cards-only Window A policy
(no skills, NP, Mystic Code, Command Spell, crits); uniform shuffle
expectation over the 15-card deck (the exact sequence is L-4, not
computable); Buster-chain probability under the frozen report's independent
position approximation; `servantAtk` = in-game displayed ATK (Fou included,
CE ATK not modelled - U-10); no passives/support (L-5 at least +/-40% worst
case), no enemy defence buffs or targeting (L-6), no crits (L-3).

## Limits

- L-1..L-8 stay declared on every result; any probe that would require an
  invented value returns UNKNOWN or FAIL, never a number (gate V8).
- The O1 band is **not** a confidence interval and O1 is **not** a
  measurement: it is a model expectation on declared frozen inputs.
- No performance, FPS, stable-30, gauge, promotion, counted-verdict or
  A-vs-B claim follows from O1.

## Alternatives not chosen

O2 turns-to-clear, O3 survival margin, O4 gauge determinism and O5
replayability/complexity remain candidates in spec section 4.2; none is
implemented or weighted in Phase 1. They would need their own owner
decision.
