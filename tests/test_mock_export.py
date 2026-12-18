"""Contract tests for the SYNTHETIC-ONLY mock verified-export adapter.

These tests use synthetic fixtures only. They prove the adapter accepts a
contract-shaped synthetic export and refuses unverified, FAIL-gated, parked,
partial or hash-mismatched inputs. They do NOT validate any real SAINTGRAPH
export (none exists) and do NOT unblock Phase 2.
"""

import hashlib
import json
import os
import tempfile
import unittest

from holmes import mock_export

HEX_A = "A" * 64
HEX_B = "B" * 64
HEX_C = "C" * 64
HEX_SHOT = "D" * 64


def _gates(**overrides):
    verdicts = {gate: "PASS" for gate in mock_export.REQUIRED_GATES}
    verdicts.update(overrides)
    return verdicts


def _manifest(**overrides):
    manifest = {
        "synthetic": True,
        "schema_version": mock_export.SCHEMA_VERSION,
        "run_id": "2026-12-17T000000Z",
        "account_id_recorded": False,
        "guest": {
            "fingerprint": "SYNTHETIC/bliss_x86_64",
            "kernel": "synthetic-kernel",
            "display": "1024x768 @ 144.06984 Hz",
        },
        "fgo_version": {"version_name": "2.141.1", "version_code": 506},
        "atlas_snapshot": {"snapshot_hash": "4b00c8", "data_ver": 2744},
        "identity_gate": {
            "report_path": "gate-report.txt",
            "report_sha256": HEX_A,
            "constants_sha256": HEX_B,
            "verdicts": _gates(),
        },
        "owner_waiver": None,
        "files": [
            {"path": "servants.jsonl", "bytes": 0, "sha256": HEX_C},
            {"path": "gate-report.txt", "bytes": 0, "sha256": HEX_A},
        ],
        "parked": [],
    }
    manifest.update(overrides)
    return manifest


def _manifest_with_verdicts(verdicts):
    manifest = _manifest()
    manifest["identity_gate"]["verdicts"] = verdicts
    return manifest


def _servant(**overrides):
    record = {
        "atlas_id": 403700,
        "collection_no": 1234,
        "class_name": "rider",
        "rarity": 5,
        "attribute": "sky",
        "cards": ["arts", "arts", "buster", "quick", "quick"],
        "level": 120,
        "skill_levels": [10, 10, 10],
        "np_level": None,
        "fou_atk": None,
        "fou_hp": None,
        "atk_displayed": None,
        "hp_displayed": None,
        "bond": None,
        "field_status": {
            "atlas_id": "D",
            "collection_no": "D",
            "class_name": "D",
            "rarity": "D",
            "attribute": "D",
            "cards": "D",
            "level": "R",
            "skill_levels": "R",
            "np_level": "U",
            "fou_atk": "U",
            "fou_hp": "U",
            "atk_displayed": "U",
            "hp_displayed": "U",
            "bond": "U",
        },
        "source": {
            "screenshot_sha256": HEX_SHOT,
            "captured_at": "2026-12-17T00:00:00Z",
        },
    }
    record.update(overrides)
    return record


def _equip_placeholder():
    return {
        "atlas_id": None,
        "level": None,
        "mlb": None,
        "atk": None,
        "hp": None,
        "effect": None,
        "equipped_by": None,
        "field_status": {field: "U" for field in mock_export.PLACEHOLDER_EQUIP_FIELDS},
    }


def _write_export_dir(root):
    """Write a minimal valid synthetic export to disk and return its manifest."""
    servants_bytes = (json.dumps(_servant(), sort_keys=True) + "\n").encode("utf-8")
    gate_bytes = b"SYNTHETIC gate report: A1-A6 PASS\n"
    with open(os.path.join(root, "servants.jsonl"), "wb") as fh:
        fh.write(servants_bytes)
    with open(os.path.join(root, "gate-report.txt"), "wb") as fh:
        fh.write(gate_bytes)
    manifest = _manifest()
    manifest["identity_gate"]["report_sha256"] = hashlib.sha256(gate_bytes).hexdigest().upper()
    manifest["files"] = [
        {
            "path": "servants.jsonl",
            "bytes": len(servants_bytes),
            "sha256": hashlib.sha256(servants_bytes).hexdigest().upper(),
        },
        {
            "path": "gate-report.txt",
            "bytes": len(gate_bytes),
            "sha256": hashlib.sha256(gate_bytes).hexdigest().upper(),
        },
    ]
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)
    return manifest


class TestMockExportAccepts(unittest.TestCase):
    def test_verified_shaped_synthetic_export_is_accepted(self):
        export = mock_export.validate_export(_manifest(), [_servant()], [])
        self.assertEqual(export.schema_version, mock_export.SCHEMA_VERSION)
        self.assertEqual(len(export.servants), 1)
        self.assertEqual(export.waived_gates, ())
        # Never a real integration.
        self.assertFalse(export.is_real_integration())

    def test_all_u_equip_placeholder_is_accepted(self):
        export = mock_export.validate_export(
            _manifest(), [_servant()], [_equip_placeholder()]
        )
        self.assertEqual(len(export.equips), 1)

    def test_adapter_declares_phase2_blocked(self):
        self.assertEqual(mock_export.PHASE2_STATUS, "BLOCKED")
        self.assertIn("synthetic", mock_export.ADAPTER_KIND)
        self.assertIn("no real SAINTGRAPH integration", mock_export.ADAPTER_KIND)


class TestMockExportRefuses(unittest.TestCase):
    def _refused(self, manifest=None, servants=None, equips=()):
        with self.assertRaises(mock_export.ExportNotVerified) as ctx:
            mock_export.validate_export(
                _manifest() if manifest is None else manifest,
                [_servant()] if servants is None else servants,
                equips,
            )
        return ctx.exception

    def test_unknown_schema_refused(self):
        exc = self._refused(manifest=_manifest(schema_version="holmes-synthetic-export/999"))
        self.assertTrue(any("unknown schema" in reason for reason in exc.reasons))

    def test_unmarked_synthetic_input_refused(self):
        exc = self._refused(manifest=_manifest(synthetic=False))
        self.assertTrue(any("synthetic-only" in reason for reason in exc.reasons))

    def test_account_id_must_be_false(self):
        exc = self._refused(manifest=_manifest(account_id_recorded=True))
        self.assertTrue(any("account_id_recorded" in reason for reason in exc.reasons))

    def test_every_non_pass_gate_refused(self):
        for gate_id in mock_export.REQUIRED_GATES:
            for verdict in ("FAIL", "PARKED", "UNKNOWN", None):
                manifest = _manifest_with_verdicts(_gates(**{gate_id: verdict}))
                exc = self._refused(manifest=manifest)
                self.assertTrue(
                    any(gate_id in reason and "not PASS" in reason for reason in exc.reasons),
                    (gate_id, verdict, exc.reasons),
                )

    def test_waived_gate_requires_a_written_waiver(self):
        exc = self._refused(manifest=_manifest_with_verdicts(_gates(A5="WAIVED")))
        self.assertTrue(any("without a written owner waiver" in r for r in exc.reasons))

    def test_waived_gate_never_carries_accepted_identity(self):
        manifest = _manifest_with_verdicts(_gates(A5="WAIVED"))
        manifest["owner_waiver"] = "Owner waived A5 in writing (synthetic record)"
        exc = self._refused(manifest=manifest)
        self.assertTrue(any("WAIVED gate" in reason for reason in exc.reasons))

    def test_parked_item_cannot_be_accepted(self):
        manifest = _manifest(
            parked=[
                {
                    "item": "svt:403700",
                    "atlas_id": 403700,
                    "reason": "ambiguous portrait",
                    "resume_point": "grid page 1 cell 3",
                }
            ]
        )
        exc = self._refused(manifest=manifest)
        self.assertTrue(any("park is not pass" in reason for reason in exc.reasons))

    def test_parked_entry_needs_reason_and_resume_point(self):
        exc = self._refused(manifest=_manifest(parked=[{"item": "svt:403700"}]))
        self.assertTrue(any("reason" in reason for reason in exc.reasons))
        self.assertTrue(any("resume_point" in reason for reason in exc.reasons))

    def test_missing_gate_report_hash_refused(self):
        manifest = _manifest()
        del manifest["identity_gate"]["report_sha256"]
        exc = self._refused(manifest=manifest)
        self.assertTrue(any("report_sha256" in reason for reason in exc.reasons))

    def test_gate_report_must_be_listed_with_matching_hash(self):
        manifest = _manifest()
        manifest["files"] = [{"path": "servants.jsonl", "bytes": 0, "sha256": HEX_C}]
        exc = self._refused(manifest=manifest)
        self.assertTrue(any("not listed in manifest files" in r for r in exc.reasons))

    def test_missing_manifest_provenance_refused(self):
        for key in ("guest", "fgo_version", "atlas_snapshot"):
            exc = self._refused(manifest=_manifest(**{key: None}))
            self.assertTrue(exc.reasons, key)

    def test_empty_servant_list_refused(self):
        with self.assertRaises(mock_export.ExportNotVerified):
            mock_export.validate_export(_manifest(), [])

    def test_missing_required_record_field_refused(self):
        record = _servant()
        del record["source"]
        exc = self._refused(servants=[record])
        self.assertTrue(any("source" in reason for reason in exc.reasons))

    def test_missing_screenshot_provenance_refused(self):
        exc = self._refused(
            servants=[_servant(source={"captured_at": "2026-12-17T00:00:00Z"})]
        )
        self.assertTrue(any("screenshot_sha256" in reason for reason in exc.reasons))

    def test_u_field_with_a_value_refused(self):
        exc = self._refused(servants=[_servant(np_level=3)])
        self.assertTrue(any("must stay null" in reason for reason in exc.reasons))

    def test_u_field_must_be_declared_u(self):
        record = _servant()
        record["field_status"]["bond"] = "R"
        exc = self._refused(servants=[record])
        self.assertTrue(any("must be declared U" in reason for reason in exc.reasons))

    def test_r_or_d_field_must_not_be_null(self):
        exc = self._refused(servants=[_servant(atlas_id=None)])
        self.assertTrue(any("is null despite status" in reason for reason in exc.reasons))

    def test_identity_field_cannot_be_u(self):
        record = _servant()
        record["field_status"]["atlas_id"] = "U"
        exc = self._refused(servants=[record])
        self.assertTrue(any("must be R or D" in reason for reason in exc.reasons))

    def test_duplicate_atlas_id_refused(self):
        exc = self._refused(servants=[_servant(), _servant()])
        self.assertTrue(any("duplicate atlas_id" in reason for reason in exc.reasons))

    def test_ce_inventory_refused(self):
        equip = _equip_placeholder()
        equip["atlas_id"] = 9400340
        exc = self._refused(equips=[equip])
        self.assertTrue(any("CE handling is blocked" in reason for reason in exc.reasons))

    def test_ce_placeholder_must_be_u(self):
        equip = _equip_placeholder()
        equip["field_status"]["level"] = "R"
        exc = self._refused(equips=[equip])
        self.assertTrue(any("must be declared U" in reason for reason in exc.reasons))


class TestMockExportLoader(unittest.TestCase):
    def test_verified_synthetic_directory_loads(self):
        with tempfile.TemporaryDirectory() as root:
            _write_export_dir(root)
            export = mock_export.load_export_dir(root)
            self.assertEqual(len(export.servants), 1)
            self.assertFalse(export.is_real_integration())

    def test_tampered_file_refused(self):
        with tempfile.TemporaryDirectory() as root:
            _write_export_dir(root)
            with open(os.path.join(root, "servants.jsonl"), "ab") as fh:
                fh.write(b" ")
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root)
            self.assertTrue(
                any("SHA-256 does not match" in reason for reason in ctx.exception.reasons)
            )

    def test_missing_listed_file_refused(self):
        with tempfile.TemporaryDirectory() as root:
            _write_export_dir(root)
            os.remove(os.path.join(root, "gate-report.txt"))
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root)
            self.assertTrue(any("missing on disk" in reason for reason in ctx.exception.reasons))

    def test_manifest_path_traversal_refused(self):
        with tempfile.TemporaryDirectory() as root:
            manifest = _write_export_dir(root)
            manifest["files"].append({"path": "../outside.txt", "bytes": 0, "sha256": HEX_C})
            with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
                json.dump(manifest, fh)
            with self.assertRaises(mock_export.ExportNotVerified) as ctx:
                mock_export.load_export_dir(root)
            self.assertTrue(
                any("not a safe relative path" in reason for reason in ctx.exception.reasons)
            )


class TestMockExportMalformedInputs(unittest.TestCase):
    """Regression tests for crashes found by deterministic mutation."""

    def test_non_object_nested_manifest_fields_refused(self):
        for key in ("guest", "fgo_version", "atlas_snapshot", "identity_gate"):
            manifest = _manifest(**{key: "not-an-object"})
            with self.assertRaises(mock_export.ExportNotVerified):
                mock_export.validate_export(manifest, [_servant()])

    def test_non_object_verdicts_refused(self):
        manifest = _manifest()
        manifest["identity_gate"]["verdicts"] = ["PASS"]
        with self.assertRaises(mock_export.ExportNotVerified):
            mock_export.validate_export(manifest, [_servant()])

    def test_unhashable_card_value_refused(self):
        record = _servant(cards=["arts", ["buster"], "arts", "quick", "quick"])
        with self.assertRaises(mock_export.ExportNotVerified):
            mock_export.validate_export(_manifest(), [record])

    def test_equip_field_status_must_be_an_object(self):
        equip = _equip_placeholder()
        equip["field_status"] = "U"
        with self.assertRaises(mock_export.ExportNotVerified):
            mock_export.validate_export(_manifest(), [_servant()], [equip])

    def test_sha256_with_trailing_newline_refused(self):
        bad = HEX_A + "\n"
        manifest = _manifest()
        manifest["identity_gate"]["report_sha256"] = bad
        manifest["files"] = [
            {"path": "servants.jsonl", "bytes": 0, "sha256": HEX_C},
            {"path": "gate-report.txt", "bytes": 0, "sha256": bad},
        ]
        with self.assertRaises(mock_export.ExportNotVerified) as ctx:
            mock_export.validate_export(manifest, [_servant()])
        self.assertTrue(any("report_sha256" in r for r in ctx.exception.reasons))

    def test_booleans_are_not_integers(self):
        for overrides in (
            {"rarity": True},
            {"level": True},
            {"atlas_id": True},
            {"collection_no": True},
        ):
            with self.assertRaises(mock_export.ExportNotVerified):
                mock_export.validate_export(_manifest(), [_servant(**overrides)])
        for path in (("fgo_version", "version_code"), ("atlas_snapshot", "data_ver")):
            manifest = _manifest()
            manifest[path[0]][path[1]] = True
            with self.assertRaises(mock_export.ExportNotVerified):
                mock_export.validate_export(manifest, [_servant()])

    def test_non_positive_ids_refused(self):
        for overrides in (
            {"atlas_id": -5},
            {"atlas_id": 0},
            {"collection_no": 0},
            {"collection_no": -1},
        ):
            with self.assertRaises(mock_export.ExportNotVerified):
                mock_export.validate_export(_manifest(), [_servant(**overrides)])


BAD_VALUES = (None, "x", [], ["x"], {}, 0, -1, True, 1.5, "A" * 64 + "\n")


class TestMockExportMutationInvariant(unittest.TestCase):
    """Deterministic fuzz invariant: malformed input is refused, never crashes."""

    def _must_not_crash(self, manifest, servants, equips=()):
        try:
            mock_export.validate_export(manifest, servants, equips)
        except mock_export.ExportNotVerified:
            pass  # the only allowed failure mode

    def test_manifest_field_mutations_never_crash(self):
        keys = (
            "synthetic",
            "schema_version",
            "run_id",
            "account_id_recorded",
            "verified",
            "real_export",
            "guest",
            "fgo_version",
            "atlas_snapshot",
            "identity_gate",
            "owner_waiver",
            "files",
            "parked",
        )
        for key in keys:
            for bad in BAD_VALUES:
                manifest = _manifest()
                manifest[key] = bad
                self._must_not_crash(manifest, [_servant()])

    def test_servant_field_mutations_never_crash(self):
        for key in list(_servant()):
            for bad in BAD_VALUES:
                record = _servant()
                record[key] = bad
                self._must_not_crash(_manifest(), [record])

    def test_nested_gate_mutations_never_crash(self):
        for key in ("report_path", "report_sha256", "constants_sha256", "verdicts"):
            for bad in BAD_VALUES:
                manifest = _manifest()
                manifest["identity_gate"][key] = bad
                self._must_not_crash(manifest, [_servant()])

    def test_equip_field_mutations_never_crash(self):
        for key in list(_equip_placeholder()):
            for bad in BAD_VALUES:
                equip = _equip_placeholder()
                equip[key] = bad
                self._must_not_crash(_manifest(), [_servant()], [equip])

    def test_loader_file_entry_mutations_never_crash(self):
        for key in ("path", "bytes", "sha256"):
            for bad in BAD_VALUES:
                with tempfile.TemporaryDirectory() as root:
                    manifest = _write_export_dir(root)
                    manifest["files"][0][key] = bad
                    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
                        json.dump(manifest, fh)
                    try:
                        mock_export.load_export_dir(root)
                    except mock_export.ExportNotVerified:
                        pass

    def test_loader_malformed_jsonl_refused(self):
        with tempfile.TemporaryDirectory() as root:
            _write_export_dir(root)
            with open(os.path.join(root, "servants.jsonl"), "w", encoding="utf-8") as fh:
                fh.write("{not json}\n")
            with self.assertRaises(mock_export.ExportNotVerified):
                mock_export.load_export_dir(root)

    def test_loader_non_object_manifest_refused(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
                json.dump([], fh)
            with self.assertRaises(mock_export.ExportNotVerified):
                mock_export.load_export_dir(root)

    def test_loader_missing_directory_refused(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(mock_export.ExportNotVerified):
                mock_export.load_export_dir(os.path.join(root, "does-not-exist"))


if __name__ == "__main__":
    unittest.main()
