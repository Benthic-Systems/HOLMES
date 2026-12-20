"""Filesystem-boundary regression tests for the synthetic mock export loader.

Covers path normalization/escape, symlinked manifest/record/report files,
weird file types and the declared resource limits. Every fixture is synthetic
(``tests.synthetic_bundle``) and written to a temporary directory. Phase 2
remains BLOCKED and no real export is involved.
"""

import hashlib
import json
import os
import tempfile
import unittest
from unittest import mock

from holmes import mock_export
from tests import synthetic_bundle

_SHA = "A" * 64


def _load_manifest(root):
    with open(os.path.join(root, "manifest.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save_manifest(root, manifest):
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)


def _add_file_entry(root, path, data=b""):
    manifest = _load_manifest(root)
    manifest["files"].append(
        {"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest().upper()}
    )
    _save_manifest(root, manifest)


def _patch_manifest_file(root, name):
    """Keep the manifest entry for ``name`` consistent with on-disk bytes."""
    manifest = _load_manifest(root)
    with open(os.path.join(root, name), "rb") as fh:
        data = fh.read()
    for entry in manifest["files"]:
        if entry.get("path") == name:
            entry["bytes"] = len(data)
            entry["sha256"] = hashlib.sha256(data).hexdigest().upper()
    _save_manifest(root, manifest)


def _refusal_reasons(test_case, root):
    with test_case.assertRaises(mock_export.ExportNotVerified) as ctx:
        mock_export.load_export_dir(root)
    return " ".join(ctx.exception.reasons)


def _symlink_or_skip(test_case, target, link):
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError) as exc:
        test_case.skipTest("symlink creation not permitted on this host: %s" % exc)


def _patch_islink_only(target):
    """Make ``os.path.islink`` report True only for ``target``.

    A portable stand-in for creating a real symlink (which needs privileges on
    some hosts): only the filesystem predicate is mocked, so the loader's
    refusal branch is exercised. Other paths keep the real behaviour.
    """
    real = os.path.islink
    target_key = os.path.normcase(os.path.abspath(target))

    def fake(path):
        try:
            key = os.path.normcase(os.path.abspath(path))
        except (OSError, ValueError):
            return real(path)
        return True if key == target_key else real(path)

    return mock.patch("holmes.mock_export.os.path.islink", side_effect=fake)


def _patch_realpath_only(target, resolved):
    """Make ``os.path.realpath`` resolve ``target`` to ``resolved``."""
    real = os.path.realpath
    target_key = os.path.normcase(os.path.abspath(target))

    def fake(path, *args, **kwargs):
        try:
            key = os.path.normcase(os.path.abspath(path))
        except (OSError, ValueError):
            return real(path, *args, **kwargs)
        return resolved if key == target_key else real(path, *args, **kwargs)

    return mock.patch("holmes.mock_export.os.path.realpath", side_effect=fake)


class TestPathBoundaries(unittest.TestCase):
    def test_parent_traversal_entry_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            _add_file_entry(root, "..\\outside.txt")
            reasons = _refusal_reasons(self, root)
        self.assertIn("not a safe relative path", reasons)

    def test_forward_slash_traversal_entry_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            _add_file_entry(root, "sub/../../outside.txt")
            reasons = _refusal_reasons(self, root)
        self.assertIn("not a safe relative path", reasons)

    def test_absolute_entry_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            _add_file_entry(root, "/outside.txt")
            reasons = _refusal_reasons(self, root)
        self.assertIn("not a safe relative path", reasons)

    @unittest.skipUnless(os.name == "nt", "drive-relative paths are Windows-specific")
    def test_drive_relative_entry_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            _add_file_entry(root, "C:outside.txt")
            reasons = _refusal_reasons(self, root)
        # Same-drive roots confine the join, so the entry is simply missing;
        # it must still be refused, never read as a file.
        self.assertTrue(reasons)

    @unittest.skipUnless(os.name == "nt", "drive-relative paths are Windows-specific")
    def test_drive_relative_path_escaping_root_refused(self):
        # A drive-relative path on a different drive resolves outside root.
        full, reason = mock_export._resolve_inside_root(r"Z:\export", "C:outside.txt")
        self.assertIsNone(full)
        self.assertIn("resolves outside the export directory", reason)

    def test_symlinked_entry_escaping_root_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            synthetic_bundle.build_bundle(root)
            target = os.path.join(outside, "outside.bin")
            with open(target, "wb") as fh:
                fh.write(b"outside bytes")
            _symlink_or_skip(self, target, os.path.join(root, "link.bin"))
            _add_file_entry(root, "link.bin", b"outside bytes")
            reasons = _refusal_reasons(self, root)
        self.assertIn("resolves outside the export directory", reasons)

    def test_symlinked_entry_inside_root_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            target = os.path.join(root, "gate-report.txt")
            _symlink_or_skip(self, target, os.path.join(root, "link.txt"))
            with open(target, "rb") as fh:
                data = fh.read()
            _add_file_entry(root, "link.txt", data)
            reasons = _refusal_reasons(self, root)
        self.assertIn("is a symlink", reasons)

    def test_directory_entry_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            os.makedirs(os.path.join(root, "dir-entry"))
            _add_file_entry(root, "dir-entry")
            reasons = _refusal_reasons(self, root)
        self.assertIn("missing on disk", reasons)


class TestFixedFileBoundaries(unittest.TestCase):
    def test_record_file_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            # Target inside the export root: the path-escape check passes and
            # the dedicated symlink refusal is reached. A target outside is
            # refused earlier by the escape check (covered by
            # test_symlinked_entry_outside_root_refused above).
            target = os.path.join(root, "gate-report.txt")
            os.remove(os.path.join(root, "servants.jsonl"))
            _symlink_or_skip(self, target, os.path.join(root, "servants.jsonl"))
            reasons = _refusal_reasons(self, root)
        self.assertIn("'servants.jsonl' is a symlink", reasons)

    def test_manifest_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            real = os.path.join(root, "manifest-real.json")
            os.rename(os.path.join(root, "manifest.json"), real)
            _symlink_or_skip(self, "manifest-real.json", os.path.join(root, "manifest.json"))
            reasons = _refusal_reasons(self, root)
        self.assertIn("manifest.json is a symlink", reasons)

    def test_record_file_replaced_by_directory_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            os.remove(os.path.join(root, "servants.jsonl"))
            os.makedirs(os.path.join(root, "servants.jsonl"))
            reasons = _refusal_reasons(self, root)
        self.assertIn("missing on disk: servants.jsonl", reasons)

    def test_manifest_replaced_by_directory_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            os.remove(os.path.join(root, "manifest.json"))
            os.makedirs(os.path.join(root, "manifest.json"))
            reasons = _refusal_reasons(self, root)
        self.assertIn("manifest.json is missing", reasons)


class TestSymlinkRefusalWithMockedFilesystem(unittest.TestCase):
    """Portable symlink-refusal checks for hosts that cannot create symlinks.

    Only the filesystem predicate for the target path is mocked; the real
    symlink tests above remain skip-when-unavailable.
    """

    def test_manifest_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with _patch_islink_only(os.path.join(root, "manifest.json")):
                reasons = _refusal_reasons(self, root)
        self.assertIn("manifest.json is a symlink", reasons)

    def test_record_file_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with _patch_islink_only(os.path.join(root, "servants.jsonl")):
                reasons = _refusal_reasons(self, root)
        self.assertIn("'servants.jsonl' is a symlink", reasons)

    def test_manifest_entry_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            _add_file_entry(root, "link.txt")
            with _patch_islink_only(os.path.join(root, "link.txt")):
                reasons = _refusal_reasons(self, root)
        self.assertIn("'link.txt' is a symlink", reasons)

    def test_manifest_entry_resolving_outside_root_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            synthetic_bundle.build_bundle(root)
            _add_file_entry(root, "link.bin")
            with _patch_realpath_only(
                os.path.join(root, "link.bin"), os.path.join(outside, "outside.bin")
            ):
                reasons = _refusal_reasons(self, root)
        self.assertIn("resolves outside the export directory", reasons)


class TestReadConsistency(unittest.TestCase):
    """The bytes that are hashed are the bytes that are parsed (one read).

    Each file is read exactly once, so a file that changes after the read
    cannot produce a verified-hash/parsed-bytes mismatch.
    """

    def test_parsed_bytes_are_the_verified_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            real = mock_export._read_bounded_file
            mutated = []

            def fake(root_path, rel, reasons, required):
                data = real(root_path, rel, reasons, required)
                if rel == "servants.jsonl" and not mutated:
                    mutated.append(rel)
                    # Change the file AFTER it was read: a second read for
                    # verification or parsing would now see broken JSON.
                    with open(os.path.join(root_path, rel), "ab") as fh:
                        fh.write(b"\n{broken\n")
                return data

            with mock.patch.object(mock_export, "_read_bounded_file", side_effect=fake):
                export = mock_export.load_export_dir(root)
        self.assertEqual(mutated, ["servants.jsonl"])
        self.assertEqual(len(export.servants), 2)

    def test_invalid_utf8_records_refused_without_crashing(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            path = os.path.join(root, "servants.jsonl")
            with open(path, "wb") as fh:
                fh.write(b"\xff\xfe{}\n")
            _patch_manifest_file(root, "servants.jsonl")
            reasons = _refusal_reasons(self, root)
        self.assertIn("not valid UTF-8", reasons)


class TestParserFailClosed(unittest.TestCase):
    """Parser errors are refusals, never uncaught exceptions."""

    def test_invalid_utf8_manifest_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with open(os.path.join(root, "manifest.json"), "wb") as fh:
                fh.write(b"\xff\xfe\x00")
            reasons = _refusal_reasons(self, root)
        self.assertIn("manifest.json is unreadable", reasons)

    def test_manifest_recursion_error_refused(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with mock.patch.object(
                mock_export.json, "load", side_effect=RecursionError("stack overflow")
            ):
                reasons = _refusal_reasons(self, root)
        self.assertIn("manifest.json is unreadable", reasons)

    def test_record_recursion_error_refused(self):
        from holmes.mock_export import _parse_jsonl

        reasons = []
        with mock.patch.object(
            mock_export.json, "loads", side_effect=RecursionError("stack overflow")
        ):
            records = _parse_jsonl("servants.jsonl", b"{}\n", reasons)
        self.assertEqual(records, [])
        self.assertTrue(any("not usable JSON" in reason for reason in reasons), reasons)


class TestResourceLimits(unittest.TestCase):
    def test_manifest_size_limit(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with mock.patch.object(mock_export, "MAX_MANIFEST_BYTES", 10):
                reasons = _refusal_reasons(self, root)
        self.assertIn("manifest.json exceeds the declared", reasons)

    def test_data_file_size_limit(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with mock.patch.object(mock_export, "MAX_DATA_FILE_BYTES", 10):
                reasons = _refusal_reasons(self, root)
        self.assertIn("exceeds the declared", reasons)

    def test_line_length_limit(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with mock.patch.object(mock_export, "MAX_LINE_BYTES", 20):
                reasons = _refusal_reasons(self, root)
        self.assertIn("line over the declared", reasons)

    def test_record_count_limit(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with mock.patch.object(mock_export, "MAX_JSONL_RECORDS", 1):
                reasons = _refusal_reasons(self, root)
        self.assertIn("more than the declared", reasons)

    def test_file_entry_count_limit(self):
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with mock.patch.object(mock_export, "MAX_MANIFEST_FILES", 1):
                reasons = _refusal_reasons(self, root)
        self.assertIn("over the declared limit", reasons)

    def test_aggregate_retained_bytes_limit(self):
        # Small patched budget: the two consumed files may not be retained
        # in aggregate beyond the declared bound.
        with tempfile.TemporaryDirectory() as root:
            synthetic_bundle.build_bundle(root)
            with mock.patch.object(mock_export, "MAX_TOTAL_RETAINED_BYTES", 10):
                reasons = _refusal_reasons(self, root)
        self.assertIn("aggregate retained export bytes", reasons)


if __name__ == "__main__":
    unittest.main()
