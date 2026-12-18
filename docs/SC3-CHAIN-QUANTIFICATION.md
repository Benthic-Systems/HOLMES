# SC-3 quantification: Buster-chain probability, exact vs independent-position

Date: 2026-12-17
Status: DESCRIPTIVE QUANTIFICATION ONLY. This record adopts NO new formula,
changes no gate constant, and does not change `damage.chain_term` or the pinned
V4 values. The frozen O1 arithmetic and ranking semantics are untouched (see
`docs/SPEC-CORRECTIONS.md` SC-3 and SC-4).

Gauge restated only, unchanged: confidence 10% (6-25), score 45/100,
canonical anim p90 [P1 protocol] 60.2 ms, target <= 33.3 ms. No performance,
FPS, stable-30, gauge or A-vs-B claim.

## What is compared

`damage.chain_term` uses the frozen damage model's independent-position form:

```text
chain = CHAINBONUS_BUSTER_RATE/1000 * 3 * meanBusterATK * (B/15)^3
```

where B is the number of Buster cards in the 15-card deck. Drawing three cards
without replacement from a uniform shuffle, the exact probability that all
three are Buster is hypergeometric:

```text
P_exact(B) = B(B-1)(B-2) / (15*14*13)
```

and the expected sum of the three drawn Buster ATKs conditioned on an
all-Buster draw is exactly `3 * meanBusterATK` (every Buster card is equally
likely at every drawn position). So the exact chain expectation would be
`rate * 3 * meanBusterATK * P_exact(B)`.

## Probability table (B = 0..15)

| B | exact `B(B-1)(B-2)/2730` | approximation `(B/15)^3` |
|---|---|---|
| 0 | 0.000000 | 0.000000 |
| 1 | 0.000000 | 0.000296 |
| 2 | 0.000000 | 0.002370 |
| 3 | 0.002198 | 0.008000 |
| 4 | 0.008791 | 0.018963 |
| 5 | 0.021978 | 0.037037 |
| 6 | 0.043956 | 0.064000 |
| 7 | 0.076923 | 0.101630 |
| 8 | 0.123077 | 0.151704 |
| 9 | 0.184615 | 0.216000 |
| 10 | 0.263736 | 0.296296 |
| 11 | 0.362637 | 0.394370 |
| 12 | 0.483516 | 0.512000 |
| 13 | 0.628571 | 0.650963 |
| 14 | 0.800000 | 0.813037 |
| 15 | 1.000000 | 1.000000 |

Reading: the approximation equals the exact value only at B = 0 and B = 15.
For every 0 < B < 15 it OVERESTIMATES: the relative gap is largest at small B,
where the exact value is smallest (B = 1: exact 0% vs 0.030%; B = 2: exact 0%
vs 0.237%; B = 3: 0.220% vs 0.800%; B = 5: 2.198% vs 3.704%). At the thirds
deck (B = 5) the approximation is 68.5% too high in probability
(0.037037 vs 0.021978).

## Impact on the O1 chain term (model expectations, not measurements)

For a thirds deck with meanBusterATK 12,000:
- approximation: 266.667
- exact: 158.242
- difference: 108.425 (about 0.93% of the V4 Rider per-turn total 11,656)

For the frozen example compositions (mean Buster ATK from the roster file):

| composition | B | mean Buster ATK | approximation | exact | difference |
|---|---|---|---|---|---|
| LOCKED-FRONT | 4 | 16,676 | 189.736 | 87.961 | 101.775 |
| SWAP-TAKERU | 5 | 17,593 | 390.956 | 231.996 | 158.960 |

These are model expectations on declared frozen inputs; they are not
measurements and say nothing about FPS, frame time or the gauge.

## Ranking semantics

`chain_term`, `turn_damage` and `rank` are unchanged, so ranking semantics are
preserved. The quantification is not consumed by any production path. For the
declared compositions and scenarios, the O1 means differ by thousands while
the chain differences are ~100-160, so no ranking flip is observed - but no
general ranking claim follows from that.

## Reproduction

Offline, standard library only:

```text
python -m unittest tests.test_damage.TestOrderedDrawOracle
python -m unittest tests.test_damage.TestOrderedDrawOracleSynthetic
```

Both classes enumerate all 15*14*13 = 2,730 ordered draws and compare the
enumeration against the marginal form; the chain test enumerates the
all-Buster draws for every B = 0..15.

- `TestOrderedDrawOracle` runs against the external FROZEN Atlas snapshot
  declared in `config/example.json` - the snapshot-backed V4/V5 evidence line.
  It is skipped by design when the snapshot is absent.
- `TestOrderedDrawOracleSynthetic` runs against the EXPLICITLY SYNTHETIC Atlas
  test double in `tests/synthetic_atlas.py`. It runs on any host without the
  snapshot and is NOT V4 evidence: its invented values are never compared with
  the frozen snapshot.

## Limitations

- Assumes a uniform shuffle without replacement; crits (L-3), passives and
  support (L-5) are outside the model.
- The approximation is retained deliberately: V4 pins the frozen model's
  published values, and replacing the formula would require re-pinning V4 with
  independent validation - not done here.
- No real roster or export is involved; Phase 2 remains BLOCKED.
