"""Integrity regression tests for the synthetic mock export adapter.

Covers the verification gaps closed in the Phase 1 hardening pass:

1. dropped-record detection from an INDEPENDENTLY supplied expected count
   (manifest ``expected_counts``) - including a truncated file whose manifest
   hash was made consistent, which only the independent count can catch;
2. conflicting ``collection_no`` values (one collectionNo on distinct svtIds,
   or different collectionNo for one svtId) - refused with IDs and record
   indices, never reconciled (G-H: the two ID systems are never equated);
3. duplicate-record diagnostics that name the offending atlas_id and every
   record index;
4. the explicit completeness-verification mode (``require_completeness``):
   missing, null, partial, invalid or mismatched counts are refused, fully
   declared matching counts are accepted and labelled COUNTS_AGREE, and
   exports without counts stay accepted by default but are labelled
   COUNTS_UNVERIFIED - a matching manifest hash alone cannot prove
   completeness, and even matching counts establish AGREEMENT only, never
   that the counts were derived independently;
5. the capture-time count attestation (contract section 4.4): counts recorded
   by the producer before the export was written, delivered SEPARATELY from
   the export and pinned by the manifest - a truncated export whose manifest
   hash AND declared counts were rewritten to match is still refused, because
   the attestation was not rewritten with it. A linked attestation is
   ATTESTATION_LINKED (attested, never proven complete).

All fixtures are synthetic (``tests.synthetic_bundle`` /
``tests.test_mock_export`` helpers); Phase 2 remains BLOCKED and no real
SAINTGRAPH export is involved.
"""

import hashlib
import json
import os
import tempfile
import unittest

from holmes import mock_export
from tests import synthetic_bundle
from tests.test_mock_export import (
    _equip_placeholder,
    _manifest,
    _servant,
    _write_export_dir,
)


def _refused(test_case, manifest, servants, equips=(), **kwargs):
    with test_case.assertRaises(mock_export.ExportNotVerified) as ctx:
        mock_export.validate_export(manifest, servants, equips, **kwargs)
    return ctx.exception


def _load_manifest(root):
    with open(os.path.join(root, "manifest.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save_manifest(root, manifest):
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)


def _truncate_and_rehash(root, name, keep_lines):
    """Drop records from a data file AND fix its manifest hash to match.

    This models a record lost before the manifest was written: every
    file-level check still passes, so only an independently supplied count
    can detect the loss.
    """
    path = os.path.join(root, name)
    with open(path, "rb") as fh:
        lines = fh.readlines()
    data = b"".join(lines[:keep_lines])
    with open(path, "wb") as fh:
        fh.write(data)
    manifest = _load_manifest(root)
    for entry in manifest["files"]:
        if entry.get("path") == name:
            entry["bytes"] = len(data)
            entry["sha256"] = hashlib.sha256(data).hexdigest().upper()
    _save_manifest(root, manifest)
    return manifest


def _attestation_line(
    run_id, servants, equips, parked_servants=0, parked_equips=0, prev=None, **overrides
):
    """One capture-time attestation line, self-hashed with the contract rule."""
    line = {
        "attestation_version": mock_export.ATTESTATION_VERSION,
        "run_id": run_id,
        "counts_recorded_at": "2026-12-17T00:00:00Z",
        "servants_count": servants,
        "equips_count": equips,
        "parked_servants": parked_servants,
        "parked_equips": parked_equips,
        "counting_method": {
            "source": (
                "in-game Enhancement grid enumeration (pages x rows per page + "
                "last page), recorded before the export files were written"
            ),
            "excluded_categories": ["Fou", "EXP"],
        },
        "prev_attestation_sha256": prev,
    }
    line.update(overrides)
    line["attestation_sha256"] = mock_export.attestation_digest(line)
    return line


def _write_attestation_ledger(root, lines):
    path = os.path.join(root, "capture-attestations.jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        for line in lines:
            fh.write(json.dumps(line, sort_keys=True) + "\n")
    return path


def _link_attestation(root, line):
    """Pin one attestation line in the export manifest (the bidirectional link)."""
    manifest = _load_manifest(root)
    manifest["capture_attestation"] = {
        "run_id": line["run_id"],
        "attestation_sha256": line["attestation_sha256"],
    }
    _save_manifest(root, manifest)
    return manifest


class TestExpectedRecordCounts(unittest.TestCase):
    """A declared count independent of the parsed file detects dropped records."""

    def test_matching_counts_are_accepted(self):
        export = mock_export.validate_export(
            _manifest(expected_counts={"servants": 2, "equips": 1}),
            [
                _servant(atlas_id=403700, collection_no=1234),
                _servant(atlas_id=405300, collection_no=1235),
            ],
            [_equip_placeholder()],
        )
        self.assertEqual((len(export.servants), len(export.equips)), (2, 1))

    def test_absent_counts_keep_previous_behaviour(self):
        export = mock_export.validate_export(_manifest(), [_servant()])
        self.assertEqual(len(export.servants), 1)

    def test_fewer_servant_records_than_declared_is_a_dropped_record(self):
        exc = _refused(self, _manifest(expected_counts={"servants": 2}), [_servant()])
        joined = " ".join(exc.reasons)
        self.assertIn("dropped-record check", joined)
        self.assertIn("expected_counts.servants=2", joined)
        self.assertIn("1 record(s) missing", joined)

    def test_fewer_equip_records_than_declared_is_a_dropped_record(self):
        exc = _refused(self, _manifest(expected_counts={"equips": 2}), [_servant()])
        self.assertIn("expected_counts.equips=2", " ".join(exc.reasons))

    def test_more_records_than_declared_is_refused(self):
        exc = _refused(
            self,
            _manifest(expected_counts={"servants": 1}),
            [_servant(atlas_id=403700), _servant(atlas_id=405300)],
        )
        self.assertIn("unexpected record", " ".join(exc.reasons))

    def test_unknown_count_key_is_refused(self):
        exc = _refused(self, _manifest(expected_counts={"servent": 1}), [_servant()])
        self.assertIn("unknown key 'servent'", " ".join(exc.reasons))

    def test_count_must_be_a_non_negative_integer(self):
        for bad in (-1, True, "2", 1.5):
            exc = _refused(self, _manifest(expected_counts={"servants": bad}), [_servant()])
            self.assertIn("non-negative integer", " ".join(exc.reasons), bad)

    def test_counts_must_be_an_object(self):
        exc = _refused(self, _manifest(expected_counts=[1]), [_servant()])
        self.assertIn("must be an object", " ".join(exc.reasons))


class TestDroppedRecordThroughTheLoader(unittest.TestCase):
    """The independent count is enforced on the real load path, not just in memory."""

    def test_truncated_hash_consistent_file_is_caught_by_the_independent_count(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)  # 2 servant records
            manifest = _truncate_and_rehash(root, "servants.jsonl", 1)
            # A hash-consistent truncated file cannot be detected at file level:
            export = mock_export.load_export_dir(root)
            self.assertEqual(len(export.servants), 1)
            # Declaring the producer's count makes the dropped record visible.
            manifest["expected_counts"] = {"servants": 2}
            _save_manifest(root, manifest)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root)
            self.assertIn("dropped-record check", " ".join(ctx.exception.reasons))

    def test_declared_counts_matching_the_bundle_load(self):
        with tempfile.TemporaryDirectory() as root:
            summary = synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            manifest["expected_counts"] = {
                "servants": summary["servant_count"],
                "equips": summary["equip_count"],
            }
            _save_manifest(root, manifest)
            export = mock_export.load_export_dir(root)
            self.assertFalse(export.is_real_integration())
            self.assertEqual(mock_export.PHASE2_STATUS, "BLOCKED")


class TestCollectionNoConflicts(unittest.TestCase):
    """collection_no is a separate ID system; a conflict is a mis-join."""

    def test_same_collection_no_for_distinct_atlas_ids_is_refused(self):
        exc = _refused(
            self,
            _manifest(),
            [
                _servant(atlas_id=403700, collection_no=1234),
                _servant(atlas_id=405300, collection_no=1234),
            ],
        )
        joined = " ".join(exc.reasons)
        self.assertIn(
            "collection_no 1234 is claimed by distinct atlas_ids [403700, 405300]", joined
        )
        self.assertIn("[0, 1]", joined)
        self.assertIn("G-H", joined)

    def test_one_atlas_id_with_conflicting_collection_no_is_refused(self):
        exc = _refused(
            self,
            _manifest(),
            [
                _servant(atlas_id=403700, collection_no=1234),
                _servant(atlas_id=403700, collection_no=1235),
            ],
        )
        joined = " ".join(exc.reasons)
        self.assertIn("atlas_id 403700 has conflicting collection_no values [1234, 1235]", joined)
        self.assertIn("[0, 1]", joined)

    def test_distinct_pairs_are_accepted(self):
        export = mock_export.validate_export(
            _manifest(),
            [
                _servant(atlas_id=403700, collection_no=1234),
                _servant(atlas_id=405300, collection_no=1235),
            ],
        )
        self.assertEqual(len(export.servants), 2)

    def test_invalid_collection_no_is_not_treated_as_a_conflict(self):
        # 0 is refused by the existing positivity rule; the conflict check
        # must not double-report it as a shared identity.
        exc = _refused(
            self,
            _manifest(),
            [
                _servant(atlas_id=403700, collection_no=0),
                _servant(atlas_id=405300, collection_no=0),
            ],
        )
        joined = " ".join(exc.reasons)
        self.assertIn("must be a positive integer", joined)
        self.assertNotIn("claimed by distinct atlas_ids", joined)


class TestDuplicateDiagnostics(unittest.TestCase):
    """Duplicate refusals name the offending ID and every record index."""

    def test_duplicate_message_names_the_id_and_every_index(self):
        exc = _refused(
            self,
            _manifest(),
            [
                _servant(atlas_id=403700, collection_no=1234),
                _servant(atlas_id=405300, collection_no=1235),
                _servant(atlas_id=403700, collection_no=1234),
            ],
        )
        joined = " ".join(exc.reasons)
        self.assertIn(
            "duplicate atlas_id 403700 among accepted servant records at indices 0, 2", joined
        )
        self.assertNotIn("duplicate atlas_id 405300", joined)

    def test_each_duplicated_id_gets_its_own_message(self):
        exc = _refused(
            self,
            _manifest(),
            [
                _servant(atlas_id=403700, collection_no=1234),
                _servant(atlas_id=405300, collection_no=1235),
                _servant(atlas_id=403700, collection_no=1234),
                _servant(atlas_id=405300, collection_no=1235),
                _servant(atlas_id=405300, collection_no=1235),
            ],
        )
        joined = " ".join(exc.reasons)
        self.assertIn(
            "duplicate atlas_id 403700 among accepted servant records at indices 0, 2", joined
        )
        self.assertIn(
            "duplicate atlas_id 405300 among accepted servant records at indices 1, 3, 4", joined
        )


class TestCompletenessModeInMemory(unittest.TestCase):
    """require_completeness=True refuses anything but fully declared, matching counts."""

    def test_missing_counts_refused(self):
        exc = _refused(self, _manifest(), [_servant()], require_completeness=True)
        joined = " ".join(exc.reasons)
        self.assertIn("completeness verification is required", joined)
        self.assertIn("no expected_counts", joined)
        self.assertIn("cannot prove completeness", joined)

    def test_null_counts_refused(self):
        exc = _refused(
            self, _manifest(expected_counts=None), [_servant()], require_completeness=True
        )
        self.assertIn("no expected_counts", " ".join(exc.reasons))

    def test_partial_counts_refused(self):
        for declared, missing in (({"servants": 1}, "equips"), ({"equips": 0}, "servants")):
            exc = _refused(
                self, _manifest(expected_counts=declared), [_servant()], require_completeness=True
            )
            self.assertIn("expected_counts.%s is missing" % missing, " ".join(exc.reasons))

    def test_invalid_counts_refused(self):
        for bad in (-1, True, "2", 1.5, None, [2]):
            exc = _refused(
                self,
                _manifest(expected_counts={"servants": bad, "equips": 0}),
                [_servant()],
                require_completeness=True,
            )
            self.assertIn("must be a non-negative integer", " ".join(exc.reasons), bad)

    def test_mismatched_counts_refused(self):
        for declared, servants, equips in (
            ({"servants": 2, "equips": 0}, [_servant()], []),
            (
                {"servants": 1, "equips": 0},
                [_servant(atlas_id=403700), _servant(atlas_id=405300)],
                [],
            ),
            ({"servants": 1, "equips": 1}, [_servant()], []),
        ):
            exc = _refused(
                self,
                _manifest(expected_counts=declared),
                servants,
                equips,
                require_completeness=True,
            )
            self.assertIn("dropped-record check", " ".join(exc.reasons))

    def test_fully_declared_matching_counts_accepted(self):
        export = mock_export.validate_export(
            _manifest(expected_counts={"servants": 1, "equips": 1}),
            [_servant()],
            [_equip_placeholder()],
            require_completeness=True,
        )
        self.assertTrue(export.counts_agree())
        self.assertEqual(export.count_agreement, mock_export.COUNTS_AGREE)

    def test_empty_count_object_refused(self):
        exc = _refused(
            self, _manifest(expected_counts={}), [_servant()], require_completeness=True
        )
        joined = " ".join(exc.reasons)
        self.assertIn("expected_counts.servants is missing", joined)
        self.assertIn("expected_counts.equips is missing", joined)

    def test_unknown_count_key_refused_in_required_mode(self):
        exc = _refused(
            self,
            _manifest(expected_counts={"servants": 1, "equips": 0, "servent": 1}),
            [_servant()],
            require_completeness=True,
        )
        self.assertIn("unknown key 'servent'", " ".join(exc.reasons))


class TestCountAgreementLabelDefaultMode(unittest.TestCase):
    """Default behaviour is unchanged; count agreement is labelled, never assumed."""

    def test_label_vocabulary_describes_agreement_only(self):
        # The vocabulary must never read as proven completeness again.
        self.assertEqual(mock_export.COUNTS_AGREE, "COUNTS_AGREE")
        self.assertEqual(mock_export.COUNTS_UNVERIFIED, "COUNTS_UNVERIFIED")
        self.assertFalse(hasattr(mock_export, "COMPLETENESS_VERIFIED"))

    def test_absent_counts_accepted_and_labelled_unverified(self):
        export = mock_export.validate_export(_manifest(), [_servant()])
        self.assertEqual(export.count_agreement, mock_export.COUNTS_UNVERIFIED)
        self.assertFalse(export.counts_agree())

    def test_partial_counts_accepted_by_default_but_labelled_unverified(self):
        export = mock_export.validate_export(
            _manifest(expected_counts={"servants": 1}), [_servant()]
        )
        self.assertFalse(export.counts_agree())

    def test_matching_counts_labelled_agreement(self):
        export = mock_export.validate_export(
            _manifest(expected_counts={"servants": 1, "equips": 0}), [_servant()]
        )
        self.assertTrue(export.counts_agree())
        self.assertEqual(export.count_agreement, mock_export.COUNTS_AGREE)

    def test_mismatched_counts_still_refused_by_default(self):
        exc = _refused(self, _manifest(expected_counts={"servants": 2}), [_servant()])
        self.assertIn("dropped-record check", " ".join(exc.reasons))


class TestCompletenessModeThroughTheLoader(unittest.TestCase):
    """The mode is enforced on the real load path, not just in memory."""

    def _truncated_dir(self, root, expected_counts=None):
        """Write the bundle, drop one servant record, fix its manifest hash."""
        summary = synthetic_bundle.build_bundle(root)
        manifest = _truncate_and_rehash(root, "servants.jsonl", 1)
        if expected_counts is not None:
            manifest["expected_counts"] = expected_counts
            _save_manifest(root, manifest)
        return summary

    def test_loader_required_mode_without_counts_refused(self):
        with tempfile.TemporaryDirectory() as root:
            _write_export_dir(root)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, require_completeness=True)
            self.assertIn("cannot prove completeness", " ".join(ctx.exception.reasons))

    def test_truncated_hash_consistent_file_loads_unverified_by_default(self):
        with tempfile.TemporaryDirectory() as root:
            self._truncated_dir(root)
            export = mock_export.load_export_dir(root)
            self.assertEqual(len(export.servants), 1)
            self.assertFalse(export.counts_agree())

    def test_truncated_hash_consistent_file_refused_in_required_mode(self):
        with tempfile.TemporaryDirectory() as root:
            self._truncated_dir(root)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, require_completeness=True)
            self.assertIn(
                "completeness verification is required", " ".join(ctx.exception.reasons)
            )

    def test_truncated_hash_consistent_file_with_true_counts_refused(self):
        with tempfile.TemporaryDirectory() as root:
            self._truncated_dir(root, expected_counts={"servants": 2, "equips": 1})
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, require_completeness=True)
            self.assertIn("dropped-record check", " ".join(ctx.exception.reasons))

    def test_full_bundle_with_matching_counts_accepted_in_required_mode(self):
        with tempfile.TemporaryDirectory() as root:
            summary = synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            manifest["expected_counts"] = {
                "servants": summary["servant_count"],
                "equips": summary["equip_count"],
            }
            _save_manifest(root, manifest)
            export = mock_export.load_export_dir(root, require_completeness=True)
            self.assertTrue(export.counts_agree())
            self.assertFalse(export.is_real_integration())
            self.assertEqual(mock_export.PHASE2_STATUS, "BLOCKED")

    def test_truncated_export_with_matching_counts_passes_count_check_but_provenance_unverified(self):
        # The declared counts were made to match the truncated file, so the
        # count check passes: it compares declared values with parsed records.
        # Nothing establishes that the counts came from a source independent
        # of those records, so the label records agreement only - never
        # proven completeness.
        with tempfile.TemporaryDirectory() as root:
            self._truncated_dir(root, expected_counts={"servants": 1, "equips": 1})
            export = mock_export.load_export_dir(root, require_completeness=True)
            self.assertEqual(len(export.servants), 1)  # one record was dropped
            self.assertTrue(export.counts_agree())
            self.assertEqual(export.count_agreement, mock_export.COUNTS_AGREE)
            # Agreement vocabulary only: no completeness or verification claim.
            self.assertNotIn("COMPLETE", export.count_agreement)
            self.assertFalse(hasattr(export, "completeness"))
            self.assertFalse(hasattr(export, "is_completeness_verified"))


class TestCaptureCountAttestation(unittest.TestCase):
    """Separate capture-time counts: attested completeness vs count agreement."""

    def _complete_export(self, root, ledger_root):
        """A full bundle linked to a matching capture-time attestation."""
        summary = synthetic_bundle.build_bundle(root)
        manifest = _load_manifest(root)
        line = _attestation_line(
            manifest["run_id"], summary["servant_count"], summary["equip_count"]
        )
        ledger = _write_attestation_ledger(ledger_root, [line])
        _link_attestation(root, line)
        return summary, line, ledger

    # -- the three required cases -------------------------------------------

    def test_complete_export_is_attested(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            self._complete_export(root, ledger_root)
            ledger = os.path.join(ledger_root, "capture-attestations.jsonl")
            export = mock_export.load_export_dir(
                root, require_attestation=True, attestation_path=ledger
            )
            self.assertTrue(export.capture_attested())
            self.assertEqual(export.capture_attestation, mock_export.ATTESTATION_LINKED)
            # The attestation changes nothing about Phase 2 or CE/identity fields.
            self.assertFalse(export.is_real_integration())
            self.assertEqual(mock_export.PHASE2_STATUS, "BLOCKED")
            for equip in export.equips:
                for field in mock_export.PLACEHOLDER_EQUIP_FIELDS:
                    self.assertIsNone(equip[field])
                    self.assertEqual(equip["field_status"][field], "U")

    def test_dropped_record_refused_when_counts_still_true(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            summary, _, ledger = self._complete_export(root, ledger_root)
            manifest = _truncate_and_rehash(root, "servants.jsonl", 1)
            manifest["expected_counts"] = {
                "servants": summary["servant_count"],
                "equips": summary["equip_count"],
            }
            _save_manifest(root, manifest)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(
                    root, require_completeness=True, attestation_path=ledger
                )
            joined = " ".join(ctx.exception.reasons)
            self.assertIn("dropped-record check", joined)
            self.assertIn("capture attestation", joined)

    def test_truncated_export_with_rewritten_manifest_and_counts_is_caught_by_attestation(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            summary = synthetic_bundle.build_bundle(root)
            # Rewrite the export: drop one record, fix the manifest hash AND
            # declare counts that match the truncated file.
            manifest = _truncate_and_rehash(root, "servants.jsonl", 1)
            manifest["expected_counts"] = {
                "servants": 1,
                "equips": summary["equip_count"],
            }
            _save_manifest(root, manifest)
            # Count agreement alone cannot tell: the rewritten counts match.
            export = mock_export.load_export_dir(root, require_completeness=True)
            self.assertTrue(export.counts_agree())
            self.assertFalse(export.capture_attested())
            # The attestation recorded at capture time - delivered SEPARATELY,
            # so the export rewrite did not touch it - still says 2 servants.
            line = _attestation_line(
                manifest["run_id"], summary["servant_count"], summary["equip_count"]
            )
            ledger = _write_attestation_ledger(ledger_root, [line])
            _link_attestation(root, line)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(
                    root, require_completeness=True, attestation_path=ledger
                )
            joined = " ".join(ctx.exception.reasons)
            self.assertIn("capture attestation", joined)
            self.assertIn("servants_count=2", joined)
            self.assertIn("1 exported + 0 parked = 1 accounted", joined)
            self.assertNotIn("dropped-record check", joined)

    # -- link and ledger integrity ------------------------------------------

    def test_in_memory_validate_accepts_linked_attestation(self):
        line = _attestation_line("2026-12-17T000000Z", 1, 1)
        export = mock_export.validate_export(
            _manifest(
                run_id="2026-12-17T000000Z",
                capture_attestation={
                    "run_id": "2026-12-17T000000Z",
                    "attestation_sha256": line["attestation_sha256"],
                },
            ),
            [_servant()],
            [_equip_placeholder()],
            capture_attestation=[line],
            require_attestation=True,
        )
        self.assertTrue(export.capture_attested())

    def test_reference_without_ledger_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            line = _attestation_line(manifest["run_id"], 2, 1)
            _link_attestation(root, line)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root)
            self.assertIn("no attestation ledger was supplied", " ".join(ctx.exception.reasons))

    def test_ledger_without_reference_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            ledger = _write_attestation_ledger(
                ledger_root, [_attestation_line(manifest["run_id"], 2, 1)]
            )
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertIn("does not reference one", " ".join(ctx.exception.reasons))

    def test_required_attestation_without_reference_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, require_attestation=True)
            self.assertIn(
                "capture attestation is required", " ".join(ctx.exception.reasons)
            )

    def test_reference_to_unknown_hash_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            _, _, _ = self._complete_export(root, ledger_root)
            manifest = _load_manifest(root)
            manifest["capture_attestation"]["attestation_sha256"] = "A" * 64
            _save_manifest(root, manifest)
            ledger = os.path.join(ledger_root, "capture-attestations.jsonl")
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertIn(
                "no line in the supplied ledger carries that self-hash",
                " ".join(ctx.exception.reasons),
            )

    def test_tampered_ledger_line_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            _, line, _ = self._complete_export(root, ledger_root)
            tampered = dict(line)
            tampered["servants_count"] = 99  # content changed, self-hash not recomputed
            ledger = _write_attestation_ledger(ledger_root, [tampered])
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertIn("self-hash does not match", " ".join(ctx.exception.reasons))

    def test_broken_chain_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            _, line, _ = self._complete_export(root, ledger_root)
            follower = _attestation_line(line["run_id"], 2, 1, prev="B" * 64)
            ledger = _write_attestation_ledger(ledger_root, [line, follower])
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertIn("chain broken", " ".join(ctx.exception.reasons))

    def test_duplicate_pinned_line_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            _, line, _ = self._complete_export(root, ledger_root)
            ledger = _write_attestation_ledger(ledger_root, [line, line])
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            joined = " ".join(ctx.exception.reasons)
            self.assertIn("appears 2 times in the ledger: the link is ambiguous", joined)
            self.assertIn("chain broken", joined)

    def test_malformed_ledger_lines_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            _, line, _ = self._complete_export(root, ledger_root)
            path = os.path.join(ledger_root, "capture-attestations.jsonl")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(line, sort_keys=True) + "\n")
                fh.write("42\n")  # valid JSON, but not an object
                fh.write("{not json\n")  # not usable JSON at all
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=path)
            joined = " ".join(ctx.exception.reasons)
            self.assertIn("is not an object", joined)
            self.assertIn("is not usable JSON", joined)

    def test_ledger_inside_export_dir_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            line = _attestation_line(manifest["run_id"], 2, 1)
            _link_attestation(root, line)
            ledger = _write_attestation_ledger(root, [line])  # wrong location on purpose
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertIn(
                "inside the export directory", " ".join(ctx.exception.reasons)
            )

    def test_run_id_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            _, line, _ = self._complete_export(root, ledger_root)
            manifest = _load_manifest(root)
            manifest["capture_attestation"]["run_id"] = "2026-01-01T000000Z"
            _save_manifest(root, manifest)
            ledger = os.path.join(ledger_root, "capture-attestations.jsonl")
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertIn("does not match manifest run_id", " ".join(ctx.exception.reasons))

    def test_attested_parks_reconcile_with_the_manifest(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as ledger_root:
            summary = synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            manifest["parked"] = [
                {
                    "item": "SYNTHETIC-PARKED-ENTRY",
                    "reason": "SYNTHETIC park reason",
                    "resume_point": "SYNTHETIC resume point",
                }
            ]
            _save_manifest(root, manifest)
            line = _attestation_line(
                manifest["run_id"],
                summary["servant_count"] + 1,
                summary["equip_count"],
                parked_servants=1,
            )
            ledger = _write_attestation_ledger(ledger_root, [line])
            _link_attestation(root, line)
            export = mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertTrue(export.capture_attested())

            # A park that is listed but not attested is refused.
            unattested = _attestation_line(
                manifest["run_id"], summary["servant_count"], summary["equip_count"]
            )
            ledger = _write_attestation_ledger(ledger_root, [unattested])
            _link_attestation(root, unattested)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root, attestation_path=ledger)
            self.assertIn(
                "every park must be attested and listed",
                " ".join(ctx.exception.reasons),
            )


if __name__ == "__main__":
    unittest.main()
