"""Cross-contract refusal smoke: a NAIVE SAINTGRAPH-shaped UNVERIFIED sample.

This represents the producer side mapping naively: a different (unknown)
schema, unverified identity with null/unknown fields, no screenshot evidence,
no passing gate record, and a manifest that declares ``verified: false`` /
``real_export: false``.

ALL fixtures are SYNTHETIC and clearly marked. Nothing here is a real
SAINTGRAPH export, and Phase 2 remains BLOCKED. The adapter must refuse the
sample fail-closed, for reasons that are independently visible (schema,
synthetic marker, gate record, identity, provenance) - not because of a
single mutated field.
"""

import hashlib
import json
import os
import tempfile
import unittest

from holmes import mock_export
from tests.test_mock_export import _manifest, _servant

_REFUSAL_FIELDS = (
    "atlas_id",
    "collection_no",
    "class_name",
    "rarity",
    "attribute",
    "cards",
    "level",
    "skill_levels",
    "np_level",
    "fou_atk",
    "fou_hp",
    "atk_displayed",
    "hp_displayed",
    "bond",
)


def _sha256(data):
    return hashlib.sha256(data).hexdigest().upper()


def _unverified_record():
    """A naive mapping attempt: every identity field null and U, no evidence."""
    record = {field: None for field in _REFUSAL_FIELDS}
    record["field_status"] = {field: "U" for field in _REFUSAL_FIELDS}
    record["source"] = {}
    return record


def _sample_manifest():
    """SAINTGRAPH-shaped but UNVERIFIED: different schema, no gate record."""
    return {
        "producer": "SYNTHETIC SAINTGRAPH-shaped sample (not a real export)",
        "schema": "saintgraph-sample/0",
        "verified": False,
        "real_export": False,
        "account_id_recorded": False,
        "identity": {
            "status": "UNVERIFIED",
            "atlas_id": None,
            "collection_no": None,
            "class_name": None,
            "rarity": None,
            "attribute": None,
            "cards": None,
        },
        "gate": {"A1": "FAIL", "A2": "NOT_RUN", "A3": "NOT_RUN", "A4": "NOT_RUN", "A5": "NOT_RUN", "A6": "NOT_RUN"},
        "files": [],
        "parked": [
            {
                "item": "svt:unknown",
                "reason": "identity unverified",
                "resume_point": "not applicable - no verified identity",
            }
        ],
    }


def _write_sample(root, manifest=None, records=None):
    """Write a synthetic sample bundle, patching file hashes when listed."""
    records = [_unverified_record()] if records is None else list(records)
    manifest = _sample_manifest() if manifest is None else manifest
    servants_bytes = b"".join(
        (json.dumps(record, sort_keys=True) + "\n").encode("utf-8") for record in records
    )
    gate_bytes = b"SYNTHETIC gate report\n"
    with open(os.path.join(root, "servants.jsonl"), "wb") as fh:
        fh.write(servants_bytes)
    with open(os.path.join(root, "gate-report.txt"), "wb") as fh:
        fh.write(gate_bytes)
    for entry in manifest.get("files") or []:
        if entry.get("path") == "servants.jsonl":
            entry["bytes"] = len(servants_bytes)
            entry["sha256"] = _sha256(servants_bytes)
        elif entry.get("path") == "gate-report.txt":
            entry["bytes"] = len(gate_bytes)
            entry["sha256"] = _sha256(gate_bytes)
    if isinstance(manifest.get("identity_gate"), dict):
        manifest["identity_gate"]["report_sha256"] = _sha256(gate_bytes)
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)
    return manifest


class TestUnverifiedSampleRefusal(unittest.TestCase):
    def _load_refused(self, root):
        with self.assertRaises(mock_export.ExportNotVerified) as ctx:
            mock_export.load_export_dir(root)
        return ctx.exception

    def test_naive_unverified_sample_refused_cross_contract(self):
        with tempfile.TemporaryDirectory() as root:
            _write_sample(root)
            exc = self._load_refused(root)
        reasons = " ".join(exc.reasons)
        # Independently visible failures, not one mutated field:
        self.assertIn("synthetic-only", reasons)
        self.assertIn("unknown schema", reasons)
        self.assertIn("identity gate A1", reasons)
        self.assertIn("must be R or D", reasons)
        self.assertIn("screenshot_sha256", reasons)

    def test_fabricated_pass_gate_does_not_rescue_null_identity(self):
        with tempfile.TemporaryDirectory() as root:
            _write_sample(root, manifest=_manifest(), records=[_unverified_record()])
            exc = self._load_refused(root)
        reasons = " ".join(exc.reasons)
        # The gate record itself is not the complaint: it claims A1-A6 PASS.
        self.assertNotIn("identity gate", reasons)
        # Null identity fields and missing evidence are still refused.
        self.assertIn("must be R or D", reasons)
        self.assertIn("screenshot_sha256", reasons)
        self.assertTrue(
            all(reason.startswith("servant record 0") for reason in exc.reasons),
            exc.reasons,
        )

    def test_manifest_declaring_unverified_refused(self):
        manifest = _manifest()
        manifest["verified"] = False
        with tempfile.TemporaryDirectory() as root:
            _write_sample(root, manifest=manifest, records=[_servant()])
            exc = self._load_refused(root)
        self.assertEqual(len(exc.reasons), 1, exc.reasons)
        self.assertIn("verified: False", exc.reasons[0])
        self.assertIn("never accepted", exc.reasons[0])

    def test_manifest_claiming_a_real_export_refused(self):
        manifest = _manifest()
        manifest["real_export"] = True
        with tempfile.TemporaryDirectory() as root:
            _write_sample(root, manifest=manifest, records=[_servant()])
            exc = self._load_refused(root)
        self.assertEqual(len(exc.reasons), 1, exc.reasons)
        self.assertIn("claims a real export", exc.reasons[0])

    def test_real_export_false_is_consistent_with_the_synthetic_mock(self):
        manifest = _manifest()
        manifest["real_export"] = False
        with tempfile.TemporaryDirectory() as root:
            _write_sample(root, manifest=manifest, records=[_servant()])
            export = mock_export.load_export_dir(root)
        self.assertEqual(len(export.servants), 1)
        self.assertFalse(export.is_real_integration())
        self.assertEqual(mock_export.PHASE2_STATUS, "BLOCKED")


if __name__ == "__main__":
    unittest.main()
