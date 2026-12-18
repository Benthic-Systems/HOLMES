"""Consumer tests for the SYNTHETIC-ONLY positive bundle generator.

The generator (``tests.synthetic_bundle``) writes a deterministic,
contract-shaped synthetic bundle. The A1-A6 PASS verdicts in that bundle are
MOCK-CONTRACT FIXTURE DATA ONLY - they exercise the mock adapter's accept
path and are NOT a real gate pass, NOT verification, NOT integration and NOT a
Phase 2 unblock. These tests prove determinism, mock-contract acceptance and
corruption refusal. No real export exists and Phase 2 remains BLOCKED.
"""

import hashlib
import json
import os
import tempfile
import unittest

from holmes import mock_export
from tests import synthetic_bundle

BUNDLE_FILES = ("manifest.json", "servants.jsonl", "equips.jsonl", "gate-report.txt")


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _load_manifest(root):
    with open(os.path.join(root, "manifest.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save_manifest(root, manifest):
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)


def _patch_manifest_file(root, name):
    """Keep the manifest file entry consistent with rewritten on-disk bytes."""
    manifest = _load_manifest(root)
    data = _read(os.path.join(root, name))
    for entry in manifest["files"]:
        if entry["path"] == name:
            entry["bytes"] = len(data)
            entry["sha256"] = hashlib.sha256(data).hexdigest().upper()
    _save_manifest(root, manifest)


class TestSyntheticBundleGenerator(unittest.TestCase):
    def test_generation_is_deterministic(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            summary_first = synthetic_bundle.build_bundle(first)
            summary_second = synthetic_bundle.build_bundle(second)
            self.assertEqual(summary_first, summary_second)
            for name in BUNDLE_FILES:
                self.assertEqual(
                    _read(os.path.join(first, name)),
                    _read(os.path.join(second, name)),
                    name,
                )

    def test_generated_bundle_accepted_by_mock_contract_only(self):
        with tempfile.TemporaryDirectory() as root:
            summary = synthetic_bundle.build_bundle(root)
            export = mock_export.load_export_dir(root)
        self.assertEqual(len(export.servants), summary["servant_count"])
        self.assertEqual(len(export.equips), summary["equip_count"])
        self.assertEqual(export.waived_gates, ())
        self.assertFalse(export.is_real_integration())
        self.assertEqual(mock_export.PHASE2_STATUS, "BLOCKED")

    def test_generator_output_is_explicitly_synthetic(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            with open(os.path.join(root, "servants.jsonl"), "r", encoding="utf-8") as fh:
                servants = [json.loads(line) for line in fh if line.strip()]
            with open(os.path.join(root, "equips.jsonl"), "r", encoding="utf-8") as fh:
                equips = [json.loads(line) for line in fh if line.strip()]
        self.assertIs(manifest["synthetic"], True)
        self.assertIs(manifest["real_export"], False)
        self.assertIs(manifest["account_id_recorded"], False)
        # No verification claim is made by a synthetic fixture.
        self.assertNotIn("verified", manifest)
        # The A1-A6 PASS values are fixture data to exercise the accept path.
        self.assertIn("not a real gate pass", manifest["fixture_note"])
        self.assertEqual(set(manifest["identity_gate"]["verdicts"].values()), {"PASS"})
        for record in servants:
            self.assertIs(record["synthetic"], True)
            self.assertTrue(record["synthetic_label"].startswith("SYNTHETIC-"))
            self.assertEqual(record["source"]["captured_at"], "SYNTHETIC")
        for record in equips:
            for field in synthetic_bundle.EQUIP_FIELDS:
                self.assertIsNone(record[field])
                self.assertEqual(record["field_status"][field], "U")


class TestSyntheticBundleCorruption(unittest.TestCase):
    def _load_refused(self, root):
        with self.assertRaises(mock_export.ExportNotVerified) as ctx:
            mock_export.load_export_dir(root)
        return ctx.exception

    def test_tampered_gate_report_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with open(os.path.join(root, "gate-report.txt"), "ab") as fh:
                fh.write(b" ")
            exc = self._load_refused(root)
        self.assertTrue(any("SHA-256 does not match" in reason for reason in exc.reasons))

    def test_synthetic_marker_flip_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            manifest["synthetic"] = False
            _save_manifest(root, manifest)
            exc = self._load_refused(root)
        self.assertTrue(any("synthetic-only" in reason for reason in exc.reasons))

    def test_real_export_marker_flip_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            manifest["real_export"] = True
            _save_manifest(root, manifest)
            exc = self._load_refused(root)
        self.assertTrue(any("claims a real export" in reason for reason in exc.reasons))

    def test_verified_marker_flip_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            manifest["verified"] = False
            _save_manifest(root, manifest)
            exc = self._load_refused(root)
        self.assertTrue(any("verified: False" in reason for reason in exc.reasons))

    def test_gate_fail_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            manifest = _load_manifest(root)
            manifest["identity_gate"]["verdicts"]["A1"] = "FAIL"
            _save_manifest(root, manifest)
            exc = self._load_refused(root)
        self.assertTrue(any("A1" in reason and "not PASS" in reason for reason in exc.reasons))

    def test_missing_provenance_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            path = os.path.join(root, "servants.jsonl")
            with open(path, "r", encoding="utf-8") as fh:
                records = [json.loads(line) for line in fh if line.strip()]
            del records[0]["source"]["screenshot_sha256"]
            data = b"".join(
                (json.dumps(record, sort_keys=True) + "\n").encode("utf-8") for record in records
            )
            with open(path, "wb") as fh:
                fh.write(data)
            _patch_manifest_file(root, "servants.jsonl")
            exc = self._load_refused(root)
        self.assertTrue(exc.reasons)
        self.assertTrue(all("screenshot_sha256" in reason for reason in exc.reasons), exc.reasons)


if __name__ == "__main__":
    unittest.main()
