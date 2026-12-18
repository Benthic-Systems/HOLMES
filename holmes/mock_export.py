"""SYNTHETIC-ONLY mock of a verified SAINTGRAPH export adapter.

This module is a MOCK. It does not talk to SAINTGRAPH, a device, adb, a VM or
the network, and it never claims a real SAINTGRAPH export. It validates
synthetic fixture dictionaries shaped like the Phase 2 integration contract
(``docs/PHASE2-INTEGRATION-CONTRACT.md``) so the contract's machine-checkable
rules can be tested OFFLINE.

HOLMES Phase 2 remains BLOCKED (``PHASE2_STATUS``): SAINTGRAPH Phase 0 is
FAIL (A1) / STOP, there is no verified roster scan, and CE identity handling
is unresolved. This adapter contains no runtime unblock flag and no real
integration path; it only refuses or accepts SYNTHETIC fixtures that carry
the declared contract shape, provenance and a passing identity-gate record.

Fail-closed rules (contract sections 3-8):

* only ``SCHEMA_VERSION`` is accepted; anything else is refused;
* the manifest must be marked ``synthetic: true`` - a real export is refused
  because no real integration exists;
* every identity gate A1..A6 must be PASS; a WAIVED gate needs a written
  owner waiver and can never carry an accepted identity;
* a parked item is never accepted as a roster record;
* every non-null field must have status R or D; every U field must be null;
* a CE inventory is refused until a CE Phase 0 exists (equip records are
  all-U placeholders or absent);
* every file listed in the manifest is verified on disk by size and
  SHA-256 before it is read;
* each file is read exactly ONCE: the bytes that are hashed against the
  manifest are the bytes that are parsed, so there is no check-then-re-read
  window. A residual path race between the containment check and the single
  ``open`` remains (no ``O_NOFOLLOW`` on Windows) and is recorded as a
  limitation;
* per-file AND aggregate resource budgets are declared and enforced before
  retention (``MAX_MANIFEST_BYTES``, ``MAX_DATA_FILE_BYTES``,
  ``MAX_TOTAL_RETAINED_BYTES``, ``MAX_LINE_BYTES``, ``MAX_MANIFEST_FILES``,
  ``MAX_JSONL_RECORDS``); exceeding one is a refusal, never a partial read;
* count agreement is LABELLED, never upgraded into proof of completeness. A
  matching manifest hash proves only that the bytes are the ones the manifest
  describes - it cannot prove no record was dropped before the manifest was
  written, because the hash covers the same files being checked. HOLMES can
  verify that DECLARED counts match the parsed records, but it cannot
  establish that those counts were derived independently of them. An export
  whose manifest declares no complete count set is therefore labelled
  ``COUNTS_UNVERIFIED``, and the explicit mode (``require_completeness=True``)
  refuses anything but fully declared, valid and matching counts for both
  servants and equips - agreement only, never proven completeness.

No performance, FPS, gauge or A-vs-B claim is made here.
"""

import hashlib
import json
import os
import re
from dataclasses import dataclass

SCHEMA_VERSION = "holmes-synthetic-export/1"

# Phase 2 stays blocked: this is a declaration, not a toggle.
PHASE2_STATUS = "BLOCKED"
ADAPTER_KIND = "synthetic-only mock (no real SAINTGRAPH integration)"

REQUIRED_GATES = ("A1", "A2", "A3", "A4", "A5", "A6")
GATE_PASS = "PASS"
GATE_WAIVED = "WAIVED"

CARD_TYPES = frozenset(("arts", "buster", "quick"))

# Fields that may be R or D when present, and U when blocked.
IDENTITY_FIELDS = ("atlas_id", "collection_no", "class_name", "rarity", "attribute", "cards")
U_FIELDS = ("np_level", "fou_atk", "fou_hp", "atk_displayed", "hp_displayed", "bond")
PLACEHOLDER_EQUIP_FIELDS = ("atlas_id", "level", "mlb", "atk", "hp", "effect", "equipped_by")

_HEX64 = re.compile(r"[0-9A-Fa-f]{64}")

# Declared resource bounds for the synthetic loader (declared, not measured).
# They are generous for synthetic fixtures and bound memory from unverified
# input; exceeding any of them is a refusal, never a partial read.
MAX_MANIFEST_BYTES = 8 * 1024 * 1024
MAX_DATA_FILE_BYTES = 64 * 1024 * 1024
MAX_LINE_BYTES = 1024 * 1024
MAX_MANIFEST_FILES = 10000
MAX_JSONL_RECORDS = 100000

# Explicit AGGREGATE budget for the consumed bytes the loader retains after the
# single-read TOCTOU fix. It is declared independently of the per-file caps so
# raising one (or adding another consumed file) cannot silently raise the
# aggregate; a deliberate change must update this declared bound too.
MAX_TOTAL_RETAINED_BYTES = 128 * 1024 * 1024

# Files whose bytes are parsed by HOLMES; they are hashed and parsed from the
# SAME single read.
CONSUMED_FILES = ("servants.jsonl", "equips.jsonl")

# Independently supplied record counts the manifest may declare. They come
# from the producer's declaration, never from the files being checked, so a
# record silently dropped between capture and export is detectable.
EXPECTED_COUNT_KEYS = ("servants", "equips")

# Count-agreement labels carried by VerifiedExport. COUNTS_AGREE means the
# manifest declared valid servants and equips counts and both matched the
# parsed records exactly. It does NOT prove those counts were derived
# independently of the records: HOLMES can check agreement, not provenance.
# COUNTS_UNVERIFIED means no complete declared count set was available to
# compare - it is NOT a statement that records are known to be missing.
COUNTS_AGREE = "COUNTS_AGREE"
COUNTS_UNVERIFIED = "COUNTS_UNVERIFIED"


class ExportNotVerified(Exception):
    """The synthetic export does not satisfy the contract. Carries reasons."""

    def __init__(self, reasons):
        self.reasons = tuple(reasons)
        super().__init__("export refused: " + "; ".join(self.reasons))


@dataclass(frozen=True)
class VerifiedExport:
    """A synthetic contract-shaped export that passed the mock validation."""

    schema_version: str
    run_id: str
    servants: tuple
    equips: tuple
    waived_gates: tuple
    count_agreement: str = COUNTS_UNVERIFIED

    def is_real_integration(self):
        """Never: this adapter is synthetic-only and Phase 2 stays BLOCKED."""
        return False

    def counts_agree(self):
        """True only when declared counts were complete, valid and matched.

        Agreement only: this does NOT establish that the declared counts came
        from a source independent of the records, so it is not proof of export
        completeness. False means agreement was not established (no complete
        count set was declared) - never that records are known to be missing.
        """
        return self.count_agreement == COUNTS_AGREE


def _is_hex64(value):
    return isinstance(value, str) and _HEX64.fullmatch(value) is not None


def _is_int(value):
    """Strict integer: JSON booleans are not counts or IDs."""
    return isinstance(value, int) and not isinstance(value, bool)


def _object(parent, key, reasons):
    """Fetch a nested object, recording a refusal instead of crashing."""
    value = parent.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        reasons.append(
            "manifest %s must be an object, got %s" % (key, type(value).__name__)
        )
        return {}
    return value


def _resolve_inside_root(root, rel):
    """Resolve a manifest-relative path inside the export directory.

    Returns ``(full_path, reason)``. ``reason`` is None only for a regular
    file that stays inside the export directory after resolution. Escapes
    (``..``, absolute, drive-relative, symlink/junction targets outside),
    symlinks and non-regular files are refused.
    """
    normalized = rel.replace("\\", "/")
    if rel.startswith(("/", "\\")) or os.path.isabs(rel) or ".." in normalized.split("/"):
        return None, "manifest file path %r is not a safe relative path" % rel
    full = os.path.join(root, *normalized.split("/"))
    real_root = os.path.realpath(root)
    try:
        inside = os.path.commonpath([real_root, os.path.realpath(full)]) == real_root
    except (OSError, ValueError):
        # Different drives or an unrepresentable path: an escape, not a file.
        inside = False
    if not inside:
        return None, "manifest file path %r resolves outside the export directory" % rel
    if os.path.islink(full):
        return None, "manifest file %r is a symlink; a frozen export must contain regular files" % rel
    if not os.path.isfile(full):
        return None, "manifest file missing on disk: %s" % rel
    return full, None


def _non_empty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _check_manifest(manifest, reasons):
    """Shape/provenance checks on the manifest. Returns the gate verdicts."""
    if not isinstance(manifest, dict):
        reasons.append("manifest is not an object")
        return {}, ()
    if manifest.get("synthetic") is not True:
        reasons.append(
            "adapter is synthetic-only and this manifest is not marked synthetic: "
            "no real SAINTGRAPH export is integrated (Phase 2 remains BLOCKED)"
        )
    if manifest.get("schema_version") != SCHEMA_VERSION:
        reasons.append(
            "unknown schema version %r (accepted: %r)" % (manifest.get("schema_version"), SCHEMA_VERSION)
        )
    if manifest.get("account_id_recorded") is not False:
        reasons.append("manifest must declare account_id_recorded: false")
    if "verified" in manifest and manifest.get("verified") is not True:
        reasons.append(
            "manifest declares verified: %r - an unverified export is never accepted"
            % (manifest.get("verified"),)
        )
    if manifest.get("real_export") is True:
        reasons.append(
            "manifest claims a real export: this adapter is synthetic-only and no real "
            "SAINTGRAPH integration exists (Phase 2 remains BLOCKED)"
        )
    if not _non_empty_str(manifest.get("run_id")):
        reasons.append("manifest run_id is missing or empty")
    guest = _object(manifest, "guest", reasons)
    for key in ("fingerprint", "kernel", "display"):
        if not _non_empty_str(guest.get(key)):
            reasons.append("manifest guest.%s is missing or empty" % key)
    fgo = _object(manifest, "fgo_version", reasons)
    if not _non_empty_str(fgo.get("version_name")):
        reasons.append("manifest fgo_version.version_name is missing or empty")
    if not _is_int(fgo.get("version_code")):
        reasons.append("manifest fgo_version.version_code must be an integer")
    atlas = _object(manifest, "atlas_snapshot", reasons)
    if not _non_empty_str(atlas.get("snapshot_hash")):
        reasons.append("manifest atlas_snapshot.snapshot_hash is missing or empty")
    if not _is_int(atlas.get("data_ver")):
        reasons.append("manifest atlas_snapshot.data_ver must be an integer")

    gate = _object(manifest, "identity_gate", reasons)
    if not _non_empty_str(gate.get("report_path")):
        reasons.append("identity_gate.report_path is missing or empty")
    if not _is_hex64(gate.get("report_sha256")):
        reasons.append("identity_gate.report_sha256 must be a 64-hex SHA-256")
    if not _is_hex64(gate.get("constants_sha256")):
        reasons.append("identity_gate.constants_sha256 must be a 64-hex SHA-256")
    verdicts = gate.get("verdicts")
    if verdicts is None:
        verdicts = {}
    elif not isinstance(verdicts, dict):
        reasons.append("identity_gate.verdicts must be an object")
        verdicts = {}

    waived = []
    for gate_id in REQUIRED_GATES:
        verdict = verdicts.get(gate_id)
        if verdict == GATE_PASS:
            continue
        if verdict == GATE_WAIVED:
            if _non_empty_str(manifest.get("owner_waiver")):
                waived.append(gate_id)
            else:
                reasons.append(
                    "identity gate %s is WAIVED without a written owner waiver" % gate_id
                )
            continue
        reasons.append(
            "identity gate %s is %r, not PASS: parked is not passed" % (gate_id, verdict)
        )
    return verdicts, tuple(waived)


def _check_parked(parked, reasons):
    """Every parked entry needs a reason and resume point; ids are reserved."""
    if not isinstance(parked, list):
        reasons.append("manifest parked list is missing or not a list")
        return set()
    parked_ids = set()
    for index, entry in enumerate(parked):
        if not isinstance(entry, dict):
            reasons.append("parked entry %d is not an object" % index)
            continue
        for key in ("item", "reason", "resume_point"):
            if not _non_empty_str(entry.get(key)):
                reasons.append("parked entry %d lacks a non-empty %r" % (index, key))
        if entry.get("atlas_id") is not None:
            if not _is_int(entry["atlas_id"]):
                reasons.append("parked entry %d atlas_id is not an integer" % index)
            else:
                parked_ids.add(entry["atlas_id"])
    return parked_ids


def _check_files(manifest, reasons):
    """Shape checks for the manifest file list (existence is checked on load)."""
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        reasons.append("manifest files list is missing or empty")
        return
    seen = set()
    by_path = {}
    for entry in entries:
        if not isinstance(entry, dict):
            reasons.append("manifest file entry is not an object")
            continue
        path = entry.get("path")
        if not _non_empty_str(path):
            reasons.append("manifest file entry has no path")
            continue
        if path in seen:
            reasons.append("duplicate manifest file %r" % path)
            continue
        seen.add(path)
        by_path[path] = entry
        if not _is_int(entry.get("bytes")) or entry["bytes"] < 0:
            reasons.append("manifest file %r has no valid byte size" % path)
        if not _is_hex64(entry.get("sha256")):
            reasons.append("manifest file %r has no 64-hex SHA-256" % path)
    if "servants.jsonl" not in by_path:
        reasons.append("manifest does not list the consumed servants.jsonl")
    gate = manifest.get("identity_gate")
    if isinstance(gate, dict):
        report_path = gate.get("report_path")
        if _non_empty_str(report_path):
            entry = by_path.get(report_path)
            if entry is None:
                reasons.append("gate report %r is not listed in manifest files" % report_path)
            elif entry.get("sha256") != gate.get("report_sha256"):
                reasons.append(
                    "gate report %r SHA-256 does not match identity_gate.report_sha256" % report_path
                )


def _check_servant(record, index, parked_ids, waived, reasons):
    where = "servant record %d" % index
    if not isinstance(record, dict):
        reasons.append("%s is not an object" % where)
        return None
    required = IDENTITY_FIELDS + ("level", "skill_levels", "field_status", "source") + U_FIELDS
    missing = [key for key in required if key not in record]
    if missing:
        reasons.append("%s is missing required fields %s" % (where, missing))
        return None
    status = record.get("field_status")
    if not isinstance(status, dict):
        reasons.append("%s field_status is not an object" % where)
        return None

    for key in IDENTITY_FIELDS + ("level", "skill_levels"):
        value = record.get(key)
        declared = status.get(key)
        if declared not in ("R", "D"):
            reasons.append("%s field %r must be R or D, got %r" % (where, key, declared))
        if value is None:
            reasons.append("%s field %r is null despite status %r" % (where, key, declared))
        if waived and key in IDENTITY_FIELDS and value is not None:
            reasons.append(
                "%s carries identity field %r under a WAIVED gate: a waived gate "
                "is never passed and its affected fields must be U" % (where, key)
            )

    for key in U_FIELDS:
        if record.get(key) is not None:
            reasons.append("%s field %r must stay null (U), got %r" % (where, key, record.get(key)))
        if status.get(key) != "U":
            reasons.append("%s field %r must be declared U, got %r" % (where, key, status.get(key)))

    source = record.get("source")
    if not isinstance(source, dict):
        reasons.append("%s source provenance is not an object" % where)
    else:
        if not _is_hex64(source.get("screenshot_sha256")):
            reasons.append("%s source.screenshot_sha256 must be a 64-hex SHA-256" % where)
        if not _non_empty_str(source.get("captured_at")):
            reasons.append("%s source.captured_at is missing or empty" % where)

    atlas_id = record.get("atlas_id")
    if not _is_int(atlas_id) or atlas_id <= 0:
        reasons.append("%s atlas_id must be a positive integer" % where)
    if not _is_int(record.get("collection_no")) or record["collection_no"] <= 0:
        reasons.append("%s collection_no must be a positive integer (kept separate from atlas_id)" % where)
    rarity = record.get("rarity")
    if not _is_int(rarity) or not 0 <= rarity <= 5:
        reasons.append("%s rarity must be an integer 0..5" % where)
    level = record.get("level")
    if not _is_int(level) or level < 1:
        reasons.append("%s level must be an integer >= 1" % where)
    cards = record.get("cards")
    if (
        not isinstance(cards, (list, tuple))
        or len(cards) != 5
        or any(not isinstance(card, str) or card not in CARD_TYPES for card in cards)
    ):
        reasons.append("%s cards must be five values from %s" % (where, sorted(CARD_TYPES)))
    skills = record.get("skill_levels")
    if (
        not isinstance(skills, (list, tuple))
        or len(skills) != 3
        or any(not _is_int(level_) or level_ < 0 for level_ in skills)
    ):
        reasons.append("%s skill_levels must be three integers >= 0" % where)
    if _is_int(atlas_id) and atlas_id in parked_ids:
        reasons.append(
            "%s accepts atlas_id %s which the manifest lists as parked: park is not pass"
            % (where, atlas_id)
        )
    return atlas_id if _is_int(atlas_id) else None


def _check_equips(records, reasons):
    for index, record in enumerate(records):
        where = "equip record %d" % index
        if not isinstance(record, dict):
            reasons.append("%s is not an object" % where)
            continue
        status = record.get("field_status")
        if not isinstance(status, dict):
            reasons.append("%s field_status must be an object" % where)
            status = {}
        for key in PLACEHOLDER_EQUIP_FIELDS:
            if key not in record:
                reasons.append("%s is missing field %r" % (where, key))
            elif record[key] is not None:
                reasons.append(
                    "%s claims CE field %r = %r: CE handling is blocked until a CE "
                    "Phase 0 exists (Phase 2 remains BLOCKED)" % (where, key, record[key])
                )
            if status.get(key) != "U":
                reasons.append("%s field %r must be declared U" % (where, key))


def _check_expected_counts(manifest, servant_records, equip_records, reasons, required=False):
    """Count-agreement check against the manifest's declared record counts.

    ``expected_counts`` is declared by the manifest. When it was derived
    independently of the record files, a record silently lost between capture
    and export is detectable: the file parses fewer records than declared. A
    partial export is never assembled. HOLMES checks the DECLARED values
    against the parsed records; it cannot establish where they came from, so
    a pass is count agreement, never proof of export completeness.

    With ``required`` - the explicit completeness-verification mode - BOTH
    counts must be present, valid and matching: a missing, null, partial,
    invalid or mismatched count is a refusal. Without it the counts stay
    optional for compatibility, exactly as before; an export that declares
    none is simply labelled COUNTS_UNVERIFIED.

    Returns COUNTS_AGREE only when both counts were declared, valid and
    matching; COUNTS_UNVERIFIED otherwise.
    """
    if not isinstance(manifest, dict):
        return COUNTS_UNVERIFIED
    expected = manifest.get("expected_counts")
    if expected is None:
        if required:
            reasons.append(
                "completeness verification is required but the manifest declares no "
                "expected_counts (%r): servants and equips counts must be declared, and a "
                "matching manifest hash alone cannot prove completeness - the hash is of "
                "the same files being checked" % (expected,)
            )
        return COUNTS_UNVERIFIED
    if not isinstance(expected, dict):
        reasons.append("manifest expected_counts must be an object")
        return COUNTS_UNVERIFIED
    agreed = True
    for key in expected:
        if key not in EXPECTED_COUNT_KEYS:
            reasons.append(
                "manifest expected_counts has unknown key %r (known: %s)"
                % (key, ", ".join(EXPECTED_COUNT_KEYS))
            )
            agreed = False
    actual = {"servants": len(servant_records), "equips": len(equip_records)}
    for key in EXPECTED_COUNT_KEYS:
        if key not in expected:
            if required:
                reasons.append(
                    "completeness verification is required but expected_counts.%s is "
                    "missing: both servants and equips must be declared" % key
                )
            # Even in default mode an undeclared count means agreement for
            # that file could not be established.
            agreed = False
            continue
        declared = expected[key]
        if not _is_int(declared) or declared < 0:
            reasons.append(
                "manifest expected_counts.%s must be a non-negative integer, got %r"
                % (key, declared)
            )
            agreed = False
            continue
        found = actual[key]
        if found < declared:
            reasons.append(
                "dropped-record check: manifest expected_counts.%s=%d but %d parsed - "
                "%d record(s) missing (a partial export is never assembled into a roster)"
                % (key, declared, found, declared - found)
            )
            agreed = False
        elif found > declared:
            reasons.append(
                "dropped-record check: manifest expected_counts.%s=%d but %d parsed - "
                "%d unexpected record(s)" % (key, declared, found, found - declared)
            )
            agreed = False
    return COUNTS_AGREE if agreed else COUNTS_UNVERIFIED


def _check_record_identity(accepted, servant_records, reasons):
    """Duplicate and collection_no consistency checks: IDs and indices included.

    ``accepted`` holds ``(record_index, atlas_id)`` for every record whose
    atlas_id is a valid positive integer. ``collection_no`` is a SEPARATE ID
    system (G-H) and is never equated with atlas_id; a conflict between the
    two systems means a mis-join, so it is refused rather than reconciled.
    """
    by_id = {}
    for index, atlas_id in accepted:
        by_id.setdefault(atlas_id, []).append(index)
    for atlas_id in sorted(by_id):
        indices = by_id[atlas_id]
        if len(indices) > 1:
            reasons.append(
                "duplicate atlas_id %d among accepted servant records at indices %s"
                % (atlas_id, ", ".join(str(index) for index in indices))
            )

    pairs = []  # (record index, atlas_id, collection_no), valid values only
    for index, atlas_id in accepted:
        record = servant_records[index]
        collection_no = record.get("collection_no") if isinstance(record, dict) else None
        if _is_int(collection_no) and collection_no > 0:
            pairs.append((index, atlas_id, collection_no))

    by_collection = {}
    for index, atlas_id, collection_no in pairs:
        by_collection.setdefault(collection_no, []).append((index, atlas_id))
    for collection_no in sorted(by_collection):
        entries = by_collection[collection_no]
        atlas_ids = sorted({atlas_id for _, atlas_id in entries})
        if len(atlas_ids) > 1:
            reasons.append(
                "collection_no %d is claimed by distinct atlas_ids %s at record indices %s: "
                "svtId and collectionNo are separate ID systems (G-H); a conflict is a "
                "mis-join, never resolved by guessing"
                % (collection_no, atlas_ids, [index for index, _ in entries])
            )

    by_id_collections = {}
    for index, atlas_id, collection_no in pairs:
        by_id_collections.setdefault(atlas_id, []).append((index, collection_no))
    for atlas_id in sorted(by_id_collections):
        entries = by_id_collections[atlas_id]
        collection_values = sorted({collection_no for _, collection_no in entries})
        if len(collection_values) > 1:
            reasons.append(
                "atlas_id %d has conflicting collection_no values %s at record indices %s"
                % (atlas_id, collection_values, [index for index, _ in entries])
            )


def validate_export(manifest, servant_records, equip_records=(), require_completeness=False):
    """Validate a synthetic export in memory. Raises ExportNotVerified.

    ``require_completeness=True`` enables the explicit completeness-
    verification mode: the manifest must declare valid servants AND equips
    counts and both must match the records exactly. The default stays
    permissive for compatibility - declared counts are still checked whenever
    present, and the returned export is labelled COUNTS_UNVERIFIED when no
    complete count set was declared. Even in the required mode HOLMES
    establishes count AGREEMENT only: it cannot verify that the declared
    counts were derived independently of the records.
    """
    reasons = []
    if not isinstance(servant_records, (list, tuple)) or not servant_records:
        reasons.append("no servant records: a partial or empty export is never assembled into a roster")
        servant_records = ()
    if not isinstance(equip_records, (list, tuple)):
        reasons.append("equip records must be a list")
        equip_records = ()

    verdicts, waived = _check_manifest(manifest, reasons)
    if isinstance(manifest, dict):
        _check_files(manifest, reasons)
        parked_ids = _check_parked(manifest.get("parked"), reasons)
    else:
        parked_ids = set()

    accepted = []
    for index, record in enumerate(servant_records):
        atlas_id = _check_servant(record, index, parked_ids, bool(waived), reasons)
        if atlas_id is not None:
            accepted.append((index, atlas_id))

    _check_record_identity(accepted, servant_records, reasons)
    count_agreement = _check_expected_counts(
        manifest,
        servant_records,
        equip_records,
        reasons,
        required=bool(require_completeness),
    )

    _check_equips(equip_records, reasons)

    if reasons:
        raise ExportNotVerified(reasons)
    return VerifiedExport(
        schema_version=manifest["schema_version"],
        run_id=manifest["run_id"],
        servants=tuple(servant_records),
        equips=tuple(equip_records),
        waived_gates=waived,
        count_agreement=count_agreement,
    )


def _read_manifest(root, reasons):
    path = os.path.join(root, "manifest.json")
    if os.path.islink(path):
        reasons.append("manifest.json is a symlink; a frozen export must contain regular files")
        return None
    if not os.path.isfile(path):
        reasons.append("manifest.json is missing")
        return None
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        reasons.append("manifest.json is unreadable: %s" % exc)
        return None
    if size > MAX_MANIFEST_BYTES:
        reasons.append("manifest.json exceeds the declared %d-byte limit" % MAX_MANIFEST_BYTES)
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, RecursionError) as exc:
        # ValueError covers JSONDecodeError and UnicodeDecodeError; a deeply
        # nested manifest raises RecursionError. All are refusals, never a crash.
        reasons.append("manifest.json is unreadable: %s" % exc)
        return None


def _read_jsonl(path, reasons, required):
    name = os.path.basename(path)
    if os.path.islink(path):
        reasons.append("%s is a symlink; a frozen export must contain regular files" % name)
        return []
    if not os.path.isfile(path):
        if required:
            reasons.append("%s is missing" % name)
        return []
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        reasons.append("%s is unreadable: %s" % (name, exc))
        return []
    if size > MAX_DATA_FILE_BYTES:
        reasons.append("%s exceeds the declared %d-byte limit" % (name, MAX_DATA_FILE_BYTES))
        return []
    records = []
    lineno = 0
    with open(path, "r", encoding="utf-8") as fh:
        while True:
            line = fh.readline(MAX_LINE_BYTES + 1)
            if not line:
                break
            lineno += 1
            if len(line) > MAX_LINE_BYTES:
                reasons.append(
                    "%s has a line over the declared %d-character limit"
                    % (name, MAX_LINE_BYTES)
                )
                return []
            if len(records) >= MAX_JSONL_RECORDS:
                reasons.append(
                    "%s has more than the declared %d records" % (name, MAX_JSONL_RECORDS)
                )
                return []
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                reasons.append("%s line %d is not JSON: %s" % (name, lineno, exc))
    return records


def _read_bounded_file(root, rel, reasons, required):
    """Read one export file ONCE with path and resource checks.

    Returns the bytes, or None on refusal/absence. Bounds are applied to the
    open handle (fstat) and to the read itself, so a file that grows after the
    check cannot exhaust memory.
    """
    full_path = os.path.join(root, *rel.replace("\\", "/").split("/"))
    if not required and not os.path.lexists(full_path):
        return None
    full, reason = _resolve_inside_root(root, rel)
    if reason is not None:
        reasons.append(reason)
        return None
    try:
        with open(full, "rb") as fh:
            size = os.fstat(fh.fileno()).st_size
            if size > MAX_DATA_FILE_BYTES:
                reasons.append("%s exceeds the declared %d-byte limit" % (rel, MAX_DATA_FILE_BYTES))
                return None
            data = fh.read(MAX_DATA_FILE_BYTES + 1)
    except OSError as exc:
        reasons.append("%s is unreadable: %s" % (rel, exc))
        return None
    if len(data) > MAX_DATA_FILE_BYTES:
        reasons.append(
            "%s grew past the declared %d-byte limit while reading" % (rel, MAX_DATA_FILE_BYTES)
        )
        return None
    return data


def _parse_jsonl(name, data, reasons):
    """Parse already-read JSONL bytes. Never re-reads the file."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        reasons.append("%s is not valid UTF-8: %s" % (name, exc))
        return []
    records = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if len(line) > MAX_LINE_BYTES:
            reasons.append(
                "%s has a line over the declared %d-character limit" % (name, MAX_LINE_BYTES)
            )
            return []
        if len(records) >= MAX_JSONL_RECORDS:
            reasons.append("%s has more than the declared %d records" % (name, MAX_JSONL_RECORDS))
            return []
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except (json.JSONDecodeError, RecursionError) as exc:
            # RecursionError: deeply nested JSON must be refused, not crash.
            reasons.append("%s line %d is not usable JSON: %s" % (name, lineno, exc))
    return records


def _verify_files(root, manifest, file_bytes, reasons):
    entries = manifest.get("files") or []
    if len(entries) > MAX_MANIFEST_FILES:
        reasons.append(
            "manifest lists %d files, over the declared limit %d"
            % (len(entries), MAX_MANIFEST_FILES)
        )
        return
    retained_bytes = 0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        rel = entry.get("path")
        if not _non_empty_str(rel):
            continue
        declared = entry.get("bytes")
        if not _is_int(declared) or declared < 0 or declared > MAX_DATA_FILE_BYTES:
            reasons.append(
                "manifest file %r declares an invalid or oversized byte size %r"
                % (rel, declared)
            )
            continue
        data = file_bytes.get(rel)
        if data is None:
            data = _read_bounded_file(root, rel, reasons, required=True)
            if data is None:
                continue
            if rel in CONSUMED_FILES:
                if retained_bytes + len(data) > MAX_TOTAL_RETAINED_BYTES:
                    reasons.append(
                        "aggregate retained export bytes would exceed the declared "
                        "%d-byte budget; refusing to retain %r"
                        % (MAX_TOTAL_RETAINED_BYTES, rel)
                    )
                else:
                    file_bytes[rel] = data
                    retained_bytes += len(data)
        if entry["bytes"] != len(data):
            reasons.append(
                "manifest file %r size %r != on-disk %d" % (rel, entry.get("bytes"), len(data))
            )
        digest = hashlib.sha256(data).hexdigest()
        if not _is_hex64(entry.get("sha256")) or entry["sha256"].lower() != digest:
            reasons.append("manifest file %r SHA-256 does not match on-disk bytes" % rel)


def load_export_dir(path, require_completeness=False):
    """Load and verify a SYNTHETIC export directory against the contract.

    Reads manifest.json, servants.jsonl and an optional equips.jsonl, verifies
    every manifest file entry by size and SHA-256, then applies the same shape
    checks as ``validate_export``. Any problem raises ExportNotVerified.

    ``require_completeness=True`` additionally requires the manifest to
    declare valid servants and equips counts and both to match exactly.
    Without it a loaded export that declares no complete count set is
    labelled COUNTS_UNVERIFIED: its manifest hash matches the files, but a
    matching hash alone cannot prove that no record was dropped before the
    manifest was written. In either case the exported label records count
    AGREEMENT only - HOLMES cannot establish that the declared counts were
    derived independently of the records.

    Each file is read exactly ONCE: the same bytes that are hashed against the
    manifest are the bytes that are parsed, so there is no check-then-re-read
    window. A residual path race between the symlink/containment check and the
    single ``open`` remains and is recorded as a limitation (no O_NOFOLLOW on
    Windows).
    """
    reasons = []
    root = os.path.abspath(path)
    manifest = _read_manifest(root, reasons)

    # Read every manifest-listed file once and keep the consumed bytes.
    file_bytes = {}
    if isinstance(manifest, dict):
        _verify_files(root, manifest, file_bytes, reasons)

    servants_bytes = file_bytes.get("servants.jsonl")
    if servants_bytes is None:
        servants_bytes = _read_bounded_file(root, "servants.jsonl", reasons, required=True)
    equips_bytes = file_bytes.get("equips.jsonl")
    if equips_bytes is None:
        equips_bytes = _read_bounded_file(root, "equips.jsonl", reasons, required=False)
        if equips_bytes:
            reasons.append("equips.jsonl is present but not verified in the manifest")

    servants = _parse_jsonl("servants.jsonl", servants_bytes or b"", reasons)
    equips = _parse_jsonl("equips.jsonl", equips_bytes or b"", reasons)

    export = None
    try:
        export = validate_export(
            manifest, servants, equips, require_completeness=require_completeness
        )
    except ExportNotVerified as exc:
        reasons.extend(exc.reasons)
    if reasons or export is None:
        raise ExportNotVerified(reasons or ["export could not be verified"])
    return export
