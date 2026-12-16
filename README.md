# HOLMES

HOLMES - offline FGO team composition optimizer for ZEROSAIL.

Official name: HOLMES (user decision 2026-12-16). Formerly referred to as
"Team Composition Optimizer" while the official name was pending.

## Status

SPECIFICATION ONLY. NO REPOSITORY EXISTED BEFORE THIS SKELETON. No
implementation, no code, no live testing. The design specification drives
all future implementation.

Specification: `E:\digitalis\part2\reports\zerosail-team-comp-calculator-spec-2026-12-16.md`
(34,363 B, SHA-256 `2EB3859743D48629EC9A00A0056CF622C2FCC1B284F422207FA2CA6EF409D382`).

## What HOLMES is

A self-contained, OFFLINE team composition calculator over the general
roster / any party. It ranks compositions from a future read-only SAINTGRAPH
roster/CE export plus frozen Atlas Academy static data, under an explicitly
chosen objective and declared hard constraints. It emits ranked compositions
and an execution-plan description. It never spawns adb, never taps, never
reads the live game, never enters a measured window, and never decides a card
in-window. Its fixed-slot output must be replayable by MEUNIERE verbatim.

## What HOLMES is NOT

- Not implemented. No code exists yet beyond this skeleton.
- Not a driver. It is a planner only.
- Not part of ZEROSAIL's build, GUI or scored measurements.
- Not an adaptive optimizer. All intelligence stays OFFLINE.
- Not an owner of its inputs: SAINTGRAPH owns the read-only roster/CE
  export; Atlas supplies static definitions only.

## Hard rules

- OFFLINE at run time. No network, no credentials, no transfer code, no
  account tokens, no save contents, no SQ, no purchases, no refills.
- Planner, not driver. Emits ranked compositions and an execution-plan
  description. Never spawns adb, never taps, never reads the live game,
  never enters a measured window, never decides a card in-window.
- Fixed-slot output must be replayable by MEUNIERE verbatim.
- Emit bounds, never false precision. Hard limits L-1..L-8 stay declared as
  non-computable where they are. Never replace a previously measured value
  without independent validation.
- Validation gate V1..V8 (see spec section 6) must pass with zero divergence
  or work STOPS. A FAIL means STOP: no build-out, no macro generation, no
  device work, no capture.
- No performance, FPS, stable-30, gauge, promotion, counted-verdict or
  A-vs-B claim. Gauge is restated only (unchanged): confidence 10% (6-25),
  score 45/100, canonical anim p90 [P1] 60.2 ms, target <= 33.3 ms.
- Do not describe planned functionality as implemented. Status is
  specification only until code exists.
- One repository, local-only. No remote, no push, no PR until the owner
  authorizes publication. Never rename packages or executables to conform
  to the ecosystem umbrella.

## Hard limits (non-computable; must be declared, never silently filled)

- L-1 Animation duration / frame count / playback data (absent from Atlas).
- L-2 Card NP gain (servant npGain NULL; only 100% CE is deterministic).
- L-3 Crit RNG (star-to-crit conversion undefined; starAbsorb unfetched).
- L-4 Deck shuffle / exact card sequence (runtime RNG).
- L-5 Passive/support uncertainty (at least +/-40% from unmodelled effects).
- L-6 Enemy model (buffs, break bars, targeting, later decks).
- L-7 Account state (blocked at SAINTGRAPH gates).
- L-8 NP speed / timing (four separate controls; unresolved).

## Validation gate (static, offline, no device; FAIL -> STOP)

V1..V8 as defined in the specification (section 6.2). V8 hard-limit
integrity: for each of L-1..L-8, a probe input requiring an invented value
must return UNKNOWN/FAIL, never a number.

## Relationship to other tools

- SAINTGRAPH: read-only roster/CE export (blocked gates G-A..G-H).
- MEUNIERE: battle driving; replays fixed-slot macros verbatim.
- ANIMUSPHERE: optional companion, on hold, no integration.
- ZEROSAIL: primary project; HOLMES is not part of its build, GUI or
  scored measurements.

## Gauge (restated, not moved)

Confidence 10% (6-25), score 45/100, canonical anim p90 [P1] 60.2 ms,
target <= 33.3 ms. No performance, FPS, stable-30, gauge, A-vs-B or
promotion claim is made by this repository.

## Layout

```text
config/            JSON schema (documentation) and example configs
docs/              design and build reports
holmes/            the package (skeleton only)
tests/             unit and offline tests
```

## Status note

No implementation yet. The next smallest action is defined in the
specification section 7: the owner picks the objective function (O1..O5) and
confirms Phase 1 may proceed on frozen/example roster data. Until then this
repository holds only the skeleton and the specification pointer.
