# HOLMES Phase 2 integration contract (VERIFIED SAINTGRAPH exports)

Date: 2026-12-17
Status: **NOT IN FORCE - PHASE 2 REMAINS BLOCKED.** This is a contract SPEC
for a future verified SAINTGRAPH export. No verified export exists today, no
code consumes one, and nothing here unblocks Phase 2. The HOLMES repository
has no export loader; it reads only the frozen example roster.

Gauge restated only, unchanged: confidence 10% (6-25), score 45/100,
canonical anim p90 [P1 protocol] 60.2 ms, target <= 33.3 ms. No performance,
FPS, stable-30, gauge, promotion, counted-verdict or A-vs-B claim.

## 1. Scope and authority

This contract defines what HOLMES may accept as a "VERIFIED SAINTGRAPH
export" once the SAINTGRAPH gates pass, and what it must refuse. It is a
readiness document only:

- No code, behavior, gate, template, threshold or config is changed.
- The O1 objective (single objective, no weighted sum) is unchanged.
- V1..V8 and the predeclared constants (SHA-256
  `812124954F67DBF28ED60BBE1616FD89387005DE243B793CE4F0F480A3AF7B39`)
  are unchanged.
- SAINTGRAPH owns the read-only capture/export; HOLMES is a consumer.
  MEUNIERE is the executor and is not part of this contract.
- Every export field is account-specific or static; no credential content,
  token, save content or account ID is ever recorded
  (`account_id_recorded: false`).

Related records: the HOLMES spec
(`zerosail-team-comp-calculator-spec-2026-12-16.md`, `2EB38597...409D382`),
the SAINTGRAPH scan redesign
(`zerosail-saintgraph-servant-scan-redesign-2026-12-16.md`, `6C9E1CDD...C41CEF0`),
and the HOLMES corrections record (`docs/SPEC-CORRECTIONS.md`, SC-1..SC-7).

## 2. Definitions

- **UNVERIFIED export**: any capture/export from a SAINTGRAPH run whose
  identity gate did not PASS. It is evidence of a capture attempt, not roster
  data, and HOLMES must refuse it.
- **VERIFIED export**: a SAINTGRAPH run whose identity gate PASSED under the
  predeclared A1-A6 rules, whose manifest hashes verify, and whose schema
  version is accepted. **None exists today.**
- **Parked**: an item the capture could not resolve. Parked is NOT passed;
  it stays unresolved with a recorded reason and resume point.
- **R**: readable from the in-game UI. **D**: derived by joining offline
  Atlas static data. **U**: unfetched/blocked - stays null, never guessed.
- **Count agreement**: the manifest's declared servants/equips counts are
  valid and equal the parsed record counts (HOLMES label `COUNTS_AGREE`,
  otherwise `COUNTS_UNVERIFIED`). It is NOT proof of completeness: the counts
  could have been derived from the same records, and HOLMES cannot establish
  their provenance.

### 2.1 Synthetic fixtures are not verification

`tests/synthetic_bundle.py` deterministically produces a contract-shaped
SYNTHETIC fixture that the mock adapter accepts. Its manifest A1-A6 `PASS`
values are MOCK-CONTRACT FIXTURE DATA ONLY: they exercise the accept path.
They are NOT a real gate pass, NOT verification of any export, NOT an
integration, and they do NOT unblock Phase 2. SAINTGRAPH's own unverified
sample is a separate producer-side artifact (no gate pass); HOLMES imports no
SAINTGRAPH data and never treats a fixture as an export.

## 3. Current identity state (why no export is verified)

Recorded state as of 2026-12-17 (SAINTGRAPH Phase 0 re-run, shared authority):

- G-A (full all-servant Atlas nice export) and G-B (face image bytes): the
  DATA is now local and frozen - full NiceServant export plus 2,083 face PNGs
  for 491 servants, manifest `086D6E96...D08552`, closed list
  `B517833D...7BA1`. **Data on disk is not a gate pass.**
- The Phase 0 gate that consumes it is **FAIL (A1) -> STOP**: 3/6 identities
  accepted under the predeclared margin rule, 3 parked fail-closed
  (runner-up had 0 inliers; the rule was NOT amended post hoc).
- A2 PASS as observed; A3 PARTIAL (class 3/3 agree, **rarity UNREADABLE**);
  A4/A6 N/A (**no grid fixture**, G-F); A5 PASS.
- G-C (Atlas face <-> in-game Enhancement portrait equivalence) is
  UNPROVEN. G-H (collectionNo vs svtId, sort direction) is UNRESOLVED.
- CE identity handling is ENTIRELY DEFERRED: no CE screen has ever been
  captured; CE work needs its own Phase 0.

Consequence: there is no `VERIFIED` identity for a single owned servant, so
there is no verified roster export of any size.

## 4. Required export envelope

Proposed envelope (from spec section 2.1; SCHEMA PROPOSAL, not implemented):
JSONL, one servant record and one equip record per item, plus a run manifest.

### 4.1 Servant record

| field | status | provenance requirement |
|---|---|---|
| atlas_id (svtId) | D | identity-join result; NEVER equated with collectionNo (G-H) |
| collection_no | D | recorded separately from atlas_id; used only when G-H declares it. Conflicting values (one collectionNo on distinct svtIds, or different collectionNo for one svtId) are refused with IDs and record indices, never reconciled |
| class_name | D | Atlas NiceServant className; must AGREE with the UI class icon/label |
| rarity | D | Atlas rarity; must AGREE with the UI stars - currently UNREADABLE, so no accept |
| attribute | D | Atlas attribute only; never read from UI |
| cards / deck | D | Atlas cards; never inferred from screenshots |
| level | R | grid (sort Lv.) |
| skill_levels | R | grid skill triad (verified unconditional) |
| np_level | R? | U until the grid fixture proves in-icon legibility |
| fou_atk / fou_hp | R? | U until the Enhancement sort-key legibility is proven |
| atk_displayed / hp_displayed | R or D | NOT a grid field: requires an approved detail pass (R), or a declared reconstruction (D) that is never mixed with a displayed value, or U |
| bond | U | not a grid field |
| source screenshot hash + capture time | REQUIRED | per record, no silent defaults |

### 4.2 Equip (CE) record

| field | status | provenance requirement |
|---|---|---|
| atlas_id | D | name join against the pinned NiceEquip export; no ID is shown in the UI |
| level | R | CE screen (none ever captured - see section 6) |
| mlb | D | only from level vs rarity lvMax (50/55/60/80/100); never assumed |
| atk / hp | D | NiceEquip atkGrowth/hpGrowth indexed level-1; must be labelled as CE ATK, never added into a displayed servant ATK (U-10, L-8) |
| effect text / functions | D | Atlas skills[].functions[]; units are Atlas units (0.1% for upCommandall/upAtk/upDropnp/upNpdamage, 0.01% for regainNp/gainNp) |
| equipped_by | U | party screen shows art only; U unless a detail pass is approved |
| cost | D | 1/3/5/9/12 by rarity; party cost cap only if the export supplies it |

### 4.3 Run manifest (REQUIRED)

- run id (UTC), schema version, export tool identity and version.
- Guest identity: build fingerprint, kernel, display mode, FGO app version
  (`2.141.1` / `506` readback).
- Atlas snapshot identity: snapshot hash (`4b00c8`), dataVer (`2744`), plus
  every source file's path/size/SHA-256.
- Capture configuration: submenus visited, sort keys and filters used
  (recorded as logged deviations), pages, counts, skipped/duplicate cells.
- Parked list with park reason and resume point per item.
- Expected record counts for servants and equips. Independence from the
  record files is a REQUIREMENT on the producer: a count derived from the
  file being checked could not detect a dropped record. A mismatch is a
  refusal - fewer parsed than declared means dropped records, more means
  unexpected ones - never a partial roster. A manifest hash that matches the
  data files proves only that the bytes are the ones the manifest describes,
  NOT that no record was dropped before the manifest was written, so a
  matching hash alone can never prove completeness. HOLMES can verify that
  DECLARED counts match the parsed records (labelled `COUNTS_AGREE`, else
  `COUNTS_UNVERIFIED`), and its explicit completeness-verification mode
  (`require_completeness`) requires both counts to be present, valid and
  exactly matching - but HOLMES cannot establish that the declared counts
  were derived independently, so the label is count agreement, never proven
  completeness.
- Gate record: the predeclared gate report path and SHA-256, constants hash
  taken BEFORE the run, and the A1-A6 verdicts.
- `account_id_recorded: false`; no credential/save content.
- `manifest.csv` of every output file (self-excluded), hashed after all
  files are written.

## 5. Identity confidence requirements (all must hold)

- IC-1 Only an export whose gate record reports **A1-A6 PASS** is accepted.
  A gate formally WAIVED in writing by the owner is recorded as `waived`,
  never as passed, and HOLMES marks the affected fields U.
- IC-2 ZERO false accepts. A wrong identity with a high score is a FAIL,
  not a pass.
- IC-3 Class AND rarity agreement on every accept. Rarity is currently
  UNREADABLE, so under this rule no servant could be accepted today.
- IC-4 Deterministic-order consistency under a declared sort, with the ID
  system (collectionNo vs svtId) and direction discovered and recorded
  before use (G-H). Do not equate the two ID systems.
- IC-5 Thresholds and margins frozen before the run; their hash is in the
  manifest. Any post-hoc change invalidates the run.
- IC-6 The recorded state is FAIL/STOP. HOLMES therefore treats EVERY
  export lacking a PASS gate record as UNVERIFIED and refuses it; a partial
  export is never assembled into a roster.

## 6. CE handling requirements

CEs remain blocked behind their own Phase 0. A CE export is acceptable only
when all of the following are true:

- CE-1 A CE Phase 0 exists and PASSES: CE screens captured at 1024x768 on the
  verified guest (list/grid and detail), with a field-legibility matrix for
  name, level, MLB, rarity, ATK/HP, effect text and equipped_by; a
  predeclared identity join with zero false accepts; constants hashed before
  the run; park-on-unknown; manifest recorded.
- CE-2 Ownership is explicit: which CEs are owned, how many copies, levels
  and MLB. Atlas defines the universe of CEs; it says NOTHING about what the
  account owns. A CE inventory is never inferred from the Atlas export.
- CE-3 U-10 is resolved with cited evidence OR carried as an explicit
  labelled assumption: whether an equipped CE's ATK is inside `servantAtk`.
  CE ATK is a separate term and is never mixed into a displayed ATK.
- CE-4 Starting gauge is used only as an Atlas fact: 100% CE = deterministic
  wave NP; 50% CE = draw-dependent remainder UNFETCHED (L-2, SC-1). No card
  NP-gain rate is invented.
- CE-5 Stacking semantics are declared per effect group (the fetched source
  is incomplete); team-wide vs self-target is recorded.
- CE-6 `equipped_by` stays U unless a party-screen detail pass is approved.
- CE-7 Until CE-1 passes, CE choice is at most a DECLARED scenario variable
  (spec 4.1), clearly labelled as not the account's real inventory.

## 7. Forbidden assumptions (fail-closed rules)

1. A parked item is NOT a pass.
2. A frozen data file on disk is NOT a gate pass.
3. The 241-servant count is a snapshot of one screen, NOT an identity.
4. svtId and collectionNo are NEVER equated (G-H unresolved).
5. The 771/1100 list counter is NOT a servant count.
6. Atlas face icons are NOT proven equal to in-game grid portraits (G-C).
7. Sort direction and primary rarity grouping are NOT assumed.
8. Fou and CE ATK are NEVER added on top of a displayed ATK (L-8, U-10).
9. A null `npGain` is NOT replaced by a rate, and NP-entity `npGain` is NOT
   used as a card rate (SC-1, L-2).
10. CE effect units are read as Atlas units only; no reinterpretation.
11. No adaptive card/skill/target choice inside a measured window - ever.
12. A grid-only capture is NOT a detail-screen source for displayed HP/ATK,
    bond or attribute.
13. Another account's export is NEVER used; `account_id_recorded` is false.
14. An UNVERIFIED export is NEVER "fixed" by guessing missing rows.
15. A record count is NEVER taken from the file it is checking: the expected
    count is declared independently, and a shorter file is a dropped record,
    not a smaller roster.
16. A matching manifest hash is NOT proof of completeness: the hash covers
    the same files being checked. Count agreement (declared counts equal to
    parsed records) is NOT proof either - HOLMES cannot establish that the
    declared counts were independently derived. An export without a complete
    declared count set is COUNTS_UNVERIFIED - never assumed complete.

## 8. Versioning, hashing and provenance expectations

- The export declares a schema version. HOLMES accepts only a version it
  knows; an unknown version is REJECTED, never parsed best-effort.
- Every consumed file is pinned in HOLMES `PINNED_INPUTS` with its SHA-256
  before use; `holmes.atlas` refuses unpinned inputs and raises
  `ProvenanceError` on mismatch (tested in `tests/test_atlas.py`).
- No runtime fetching: all data is ingested from frozen on-disk snapshots.
- The export directory is immutable once written; re-captures are NEW
  exports with new run ids, never edits.
- The client-version link stays caveated (U-11): the Atlas API has no
  client-version field, so the recorded app version readback plus the
  one calibration datum is all the provenance there is.
- Deterministic ordering: the sort keys and filter state used are recorded;
  the ID system is recorded once G-H is resolved.
- Parked list and resume points are part of the export, not an appendix.

## 9. HOLMES consumption rules (fail-closed)

- HOLMES reads only a VERIFIED export, never a raw capture directory.
- Completeness is a label, not an assumption: an import accepted without a
  complete declared count set is `COUNTS_UNVERIFIED` and is never presented
  as complete. `COUNTS_AGREE` records that declared counts matched the parsed
  records - not that they were independently derived. The
  completeness-verification mode must be enabled by the consumer, never by
  the manifest declaring itself complete.
- Every U field stays null; any composition that requires it is UNKNOWN
  (parked), never guessed.
- PASS on a composition means the O1 arithmetic completed on known inputs
  (SC-6), not a validated prediction.
- Ranking stays O1-only with the declared lexicographic hierarchy; the
  tie-break ID system is recorded once decided (SC-5).
- The planner stays OFFLINE: it never spawns adb, never taps, never reads the
  live game, never enters a measured window.

## 10. Acceptance checklist for a future VERIFIED export

- [ ] SAINTGRAPH Phase 0 gate PASS (A1-A6), or a written owner waiver
      recorded as waived.
- [ ] Grid fixture captured and field legibility recorded (G-F, A6).
- [ ] Rarity readable and class+rarity agreement enforced (A3).
- [ ] G-H resolved: ID system and sort direction recorded.
- [ ] Manifest complete: hashes, guest identity, app version, Atlas snapshot.
- [ ] Servant and equip counts declared and matched (without them the export
      is COUNTS_UNVERIFIED), with their independence from the record files
      evidenced by the producer's process - HOLMES can check agreement only.
- [ ] Parked list included; no park treated as an accept.
- [ ] CE Phase 0 passed before any real CE inventory is used.
- [ ] U-10 policy decided before any CE ATK term enters O1.
- [ ] HOLMES owner decisions recorded: CE scope mode (D-CE1) and U-10
      policy (D-CE3) from the Phase 2 readiness assessment.

No box is checked today.

## 11. Explicit blocked status

**HOLMES Phase 2 remains BLOCKED** pending SAINTGRAPH G-A/G-B and CE
handling. This document does not change that status, does not authorize
implementation, and is not evidence that any gate has passed. Unblocking
requires owner decisions and passed upstream gates; none is requested or
started here.

No performance, FPS, stable-30, gauge, promotion, counted-verdict or A-vs-B
claim is made. Gauge restated only and unchanged: confidence 10% (6-25),
score 45/100, canonical anim p90 [P1 protocol] 60.2 ms, target <= 33.3 ms.
