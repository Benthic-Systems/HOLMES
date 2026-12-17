"""End-to-end bundle smoke tests for the SYNTHETIC-ONLY mock export adapter.

Each test writes a complete synthetic export bundle (manifest + JSONL records
+ gate report) to a temporary directory and runs it through
``mock_export.load_export_dir`` - the full loader path, including on-disk hash
verification - rather than mutating single fields in memory.

The bundle builders are reused from ``tests.test_mock_export`` so the
fixtures stay in one place. Everything here is synthetic: there is no real
SAINTGRAPH export, and Phase 2 remains BLOCKED.
"""

import hashlib
import json
import os
import tempfile
import unittest

from holmes import mock_export
from tests.test_mock_export import _equip_placeholder, _manifest, _servant


def _sha256(data):
    return hashlib.sha256(data).hexdigest().upper()


def _write(path, data):
    with open(path, "wb") as fh:
        fh.write(data)


def _write_bundle(root, servants=None, equips=None, mutate=None):
    """Write a complete synthetic bundle and return its manifest.

    ``mutate`` receives the manifest after the file hashes are filled in, so a
    test can break exactly one contract property while the bundle stays
    otherwise well formed.
    """
    servants = [_servant()] if servants is None else list(servants)
    equips = [_equip_placeholder()] if equips is None else list(equips)
    servants_bytes = b"".join(
        (json.dumps(record, sort_keys=True) + "\n").encode("utf-8") for record in servants
    )
    equips_bytes = b"".join(
        (json.dumps(record, sort_keys=True) + "\n").encode("utf-8") for record in equips
    )
    gate_bytes = b"SYNTHETIC gate report: A1-A6 PASS\n"
    _write(os.path.join(root, "servants.jsonl"), servants_bytes)
    _write(os.path.join(root, "equips.jsonl"), equips_bytes)
    _write(os.path.join(root, "gate-report.txt"), gate_bytes)

    manifest = _manifest()
    manifest["identity_gate"]["report_sha256"] = _sha256(gate_bytes)
    manifest["files"] = [
        {"path": "servants.jsonl", "bytes": len(servants_bytes), "sha256": _sha256(servants_bytes)},
        {"path": "equips.jsonl", "bytes": len(equips_bytes), "sha256": _sha256(equips_bytes)},
        {"path": "gate-report.txt", "bytes": len(gate_bytes), "sha256": _sha256(gate_bytes)},
    ]
    if mutate is not None:
        mutate(manifest)
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)
    return manifest


class TestExportBundleSmoke(unittest.TestCase):
    def _load_refused(self, root):
        with self.assertRaises(mock_export.ExportNotVerified) as ctx:
            mock_export.load_export_dir(root)
        return ctx.exception

    def test_verified_shaped_bundle_accepted_end_to_end(self):
        with tempfile.TemporaryDirectory() as root:
            _write_bundle(
                root,
                servants=[
                    _servant(atlas_id=403700, collection_no=1234),
                    _servant(atlas_id=405300, collection_no=5678),
                ],
            )
            export = mock_export.load_export_dir(root)
            self.assertEqual(len(export.servants), 2)
            self.assertEqual(len(export.equips), 1)
            self.assertEqual(export.waived_gates, ())
            self.assertFalse(export.is_real_integration())
            self.assertEqual(mock_export.PHASE2_STATUS, "BLOCKED")

    def test_gate_fail_bundle_refused(self):
        def mutate(manifest):
            manifest["identity_gate"]["verdicts"]["A1"] = "FAIL"

        with tempfile.TemporaryDirectory() as root:
            _write_bundle(root, mutate=mutate)
            exc = self._load_refused(root)
            self.assertTrue(any("A1" in reason and "not PASS" in reason for reason in exc.reasons))

    def test_gate_parked_bundle_refused(self):
        def mutate(manifest):
            manifest["identity_gate"]["verdicts"]["A3"] = "PARKED"

        with tempfile.TemporaryDirectory() as root:
            _write_bundle(root, mutate=mutate)
            exc = self._load_refused(root)
            self.assertTrue(any("parked is not passed" in reason for reason in exc.reasons))

    def test_parked_item_accepted_in_bundle_refused(self):
        def mutate(manifest):
            manifest["parked"] = [
                {
                    "item": "svt:403700",
                    "atlas_id": 403700,
                    "reason": "ambiguous portrait",
                    "resume_point": "grid page 1 cell 3",
                }
            ]

        with tempfile.TemporaryDirectory() as root:
            _write_bundle(root, mutate=mutate)
            exc = self._load_refused(root)
            self.assertTrue(any("park is not pass" in reason for reason in exc.reasons))

    def test_missing_provenance_bundle_refused(self):
        with tempfile.TemporaryDirectory() as root:
            _write_bundle(
                root,
                servants=[_servant(source={"captured_at": "2026-12-17T00:00:00Z"})],
            )
            exc = self._load_refused(root)
            self.assertTrue(any("screenshot_sha256" in reason for reason in exc.reasons))

    def test_missing_hash_bundle_refused(self):
        def mutate(manifest):
            manifest["identity_gate"]["report_sha256"] = None

        with tempfile.TemporaryDirectory() as root:
            _write_bundle(root, mutate=mutate)
            exc = self._load_refused(root)
            self.assertTrue(any("report_sha256" in reason for reason in exc.reasons))

    def test_synthetic_marker_missing_bundle_refused(self):
        def mutate(manifest):
            manifest["synthetic"] = False

        with tempfile.TemporaryDirectory() as root:
            _write_bundle(root, mutate=mutate)
            exc = self._load_refused(root)
            self.assertTrue(any("synthetic-only" in reason for reason in exc.reasons))

    def test_bad_schema_bundle_refused(self):
        def mutate(manifest):
            manifest["schema_version"] = "holmes-synthetic-export/999"

        with tempfile.TemporaryDirectory() as root:
            _write_bundle(root, mutate=mutate)
            exc = self._load_refused(root)
            self.assertTrue(any("unknown schema" in reason for reason in exc.reasons))


if __name__ == "__main__":
    unittest.main()
