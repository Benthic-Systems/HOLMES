# HOLMES

HOLMES - offline FGO team composition optimizer for ZEROSAIL.

Official name: HOLMES (user decision 2026-12-16). Formerly referred to as
"Team Composition Optimizer" while the official name was pending.

## Status

SPECIFICATION plus a THIN OFFLINE PHASE 1 CALCULATOR. The package implements
objective O1 on the frozen example roster with the predeclared validation
gate V1..V8; there is no general-roster search, no SAINTGRAPH integration and
no live/device code. Public repository:
`https://github.com/Benthic-Systems/HOLMES` (published by the owner).

The package also carries a SYNTHETIC-ONLY mock export adapter
(`holmes/mock_export.py`) with contract, smoke, fuzz and boundary tests. It is
a test double for the Phase 2 integration contract - NOT SAINTGRAPH
integration, and no real export is claimed verified. An export is labelled
`COUNTS_AGREE` only when the manifest's declared record counts match the
parsed records, and `COUNTS_UNVERIFIED` otherwise; `require_completeness=True`
refuses anything less than fully declared, valid and matching counts. Even
then this is count agreement: HOLMES cannot establish that the declared
counts were derived independently, so it never claims export completeness.
The stronger class is the capture attestation: SAINTGRAPH records the counts
it enumerated from the UI before writing the export, in a hash-chained
ledger kept outside the export and delivered separately; the manifest pins
one line. HOLMES then labels `ATTESTATION_LINKED` at most - attested capture
completeness, still never proof.

**Phase 2 remains BLOCKED** pending SAINTGRAPH G-A/G-B and CE handling.
`docs/PHASE2-INTEGRATION-CONTRACT.md` records the export contract; it does not
unblock Phase 2.

Specification: the ZEROSAIL team-comp calculator specification
(`zerosail-team-comp-calculator-spec-2026-12-16.md`, an external ZEROSAIL
research record; 34,363 B, SHA-256
`2EB3859743D48629EC9A00A0056CF622C2FCC1B284F422207FA2CA6EF409D382`).

Objective decision: **O1 - expected damage per turn**, single objective, no
weighted sum (owner reply "o1", 2026-12-16). Record:
`docs/decisions/2026-12-16-o1-objective.md`.

Phase 1 evidence: gate V1..V8 PASSED with zero divergence on the frozen
inputs (see `docs/PHASE1-O1.md` for the verdict table, hashes and limits).
Dated corrections to the external specification (SC-1..SC-7) are recorded in
`docs/SPEC-CORRECTIONS.md`; the spec itself is not edited in place.

## What HOLMES is

A self-contained, OFFLINE team composition calculator over the general
roster / any party. It ranks compositions from a future read-only SAINTGRAPH
roster/CE export plus frozen Atlas Academy static data, under an explicitly
chosen objective and declared hard constraints. It emits ranked compositions
and an execution-plan description. It never spawns adb, never taps, never
reads the live game, never enters a measured window, and never decides a card
in-window. Its fixed-slot output must be replayable by MEUNIERE verbatim.

## What HOLMES is NOT

- Not a driver. It is a planner only.
- Not part of ZEROSAIL's build, GUI or scored measurements.
- Not an adaptive optimizer. All intelligence stays OFFLINE.
- Not an owner of its inputs: SAINTGRAPH owns the read-only roster/CE
  export; Atlas supplies static definitions only.
- Not a general-roster optimizer yet: Phase 1 scores the declared frozen
  example compositions only.
- Not an exact simulator: it emits model expectations and declared bands,
  never point truth.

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
  specification plus the thin Phase 1 calculator until more code exists.
- One repository, published by the owner at
  `https://github.com/Benthic-Systems/HOLMES`. Never rename packages or
  executables to conform to the ecosystem umbrella.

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

## Usage

```text
python -m holmes.cli run  --config <local-config.json> [--out PATH]
python -m holmes.cli gate --config <local-config.json> --out-dir DIR
python -m unittest discover
```

`<local-config.json>` is a private copy of the `config/example.json` template
pointed at the external frozen Atlas snapshot (see `config/README.md`).

`run` computes O1 for every declared composition x enemy scenario and prints
canonical JSON (byte-identical for identical inputs). `gate` writes the gate
constants first, runs V1..V8, writes the evidence bundle and prints the
manifest SHA-256. The frozen input directories are declared in the config;
nothing is fetched.

## Offline testing

Standard library only - no dependency installation and no network.

```text
python -m unittest discover
```

- Expected skips: the four real-symlink boundary tests when the host cannot
  create symlinks; portable mocked-filesystem tests cover the same refusal
  logic.
- Data-dependent tests need the external frozen Atlas snapshot.
  `config/example.json` is a portable template containing a
  `<ZEROSAIL_PART2_EVIDENCE>` placeholder; set `HOLMES_CONFIG` to a private
  local config to run them (see `config/README.md`). When the snapshot is
  absent those tests are skipped by design, never failed.
- Strict verification: set `HOLMES_STRICT=1` to turn missing-frozen-data
  skips into FAILURES, so a verification run cannot pass by skipping the
  V1..V8 gate (`HOLMES_STRICT=1 python -m unittest discover`; PowerShell:
  `$env:HOLMES_STRICT="1"` first). Environmental skips (real-symlink tests
  without the host privilege) are unaffected.
- The synthetic fixtures are deterministic (`tests/synthetic_bundle.py`); all
  mock-export fixtures are marked synthetic and are not SAINTGRAPH data.
- Count agreement is explicit: a loaded export without a complete declared
  count set is labelled `COUNTS_UNVERIFIED` (a matching manifest hash cannot
  prove completeness), and the completeness-verification mode refuses
  missing, null, partial, invalid or mismatched counts. The label records
  agreement only - it cannot prove the counts were independently derived.
  Default behaviour is unchanged.
- Capture attestation is a separate artifact: a manifest-pinned line from a
  hash-chained ledger delivered outside the export directory, reconciled as
  exported + parked == enumerated. A truncated export whose manifest and
  counts were rewritten to match is still refused, because the capture-time
  record was not rewritten with it. The label is `ATTESTATION_LINKED` at
  most - attested, not proven.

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
config/            example config and frozen example roster
docs/              design records (decisions/, PHASE1-O1.md,
                   SPEC-CORRECTIONS.md, PHASE2-INTEGRATION-CONTRACT.md,
                   SC3-CHAIN-QUANTIFICATION.md)
holmes/            the package:
  atlas.py         frozen Atlas access, hash-pinned, read-only
  config.py        config loading/validation, offline-only gate
  damage.py        card-damage engine (frozen damage-model arithmetic)
  gate.py          validation gate V1..V8 (predeclared constants)
  hardlimits.py    L-1..L-8 declarations and probes
  mock_export.py   SYNTHETIC-ONLY mock verified-export adapter (no real
                   SAINTGRAPH integration; Phase 2 stays BLOCKED)
  model.py         data model with field status R/D/U
  objective.py     O1 (single objective, no weighted sum)
  roster.py        frozen example roster + Atlas join
  search.py        declared compositions, ranking
  validate.py      validation entry points
  cli.py           run / gate commands
tests/             offline unit tests (no device); synthetic_bundle.py builds
                   deterministic synthetic export fixtures
```
