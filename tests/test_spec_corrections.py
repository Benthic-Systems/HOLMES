"""Integrity tests for the dated specification-corrections record.

The external specification is frozen and its SHA-256 is pinned in the gate
constants; corrections are appended to docs/SPEC-CORRECTIONS.md instead of
editing the spec. These tests keep the record honest: it must cite the same
pinned spec hash, its correction IDs must be unique and dated-record shaped,
and the corrections that O1 depends on must still be present.
"""

import os
import re
import unittest

from holmes.gate import GATE_CONSTANTS

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORRECTIONS_PATH = os.path.join(REPO_ROOT, "docs", "SPEC-CORRECTIONS.md")

REQUIRED_CORRECTIONS = ("SC-1", "SC-2", "SC-3", "SC-4", "SC-5")


class TestSpecCorrectionsRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(CORRECTIONS_PATH, "r", encoding="utf-8") as fh:
            cls.text = fh.read()

    def test_cites_the_pinned_spec_hash(self):
        # Same hash as the gate constants: the record cannot silently drift
        # to a different specification revision.
        self.assertIn(GATE_CONSTANTS["spec_sha256"], self.text)

    def test_spec_is_not_edited_in_place(self):
        self.assertIn("NOT edited", self.text)
        self.assertIn("SC-7", self.text)

    def test_correction_ids_are_unique_and_have_a_status(self):
        ids = re.findall(r"^\| (SC-\d+) \|", self.text, re.MULTILINE)
        self.assertGreaterEqual(len(ids), len(REQUIRED_CORRECTIONS))
        self.assertEqual(len(ids), len(set(ids)))
        for match in re.finditer(r"^\| (SC-\d+) \|.*\|$", self.text, re.MULTILINE):
            cells = [cell.strip() for cell in match.group(0).strip().strip("|").split("|")]
            self.assertEqual(len(cells), 4, cells)
            self.assertTrue(cells[3], "SC row lacks a status: %s" % cells[0])

    def test_o1_relevant_corrections_are_present(self):
        for correction_id in REQUIRED_CORRECTIONS:
            self.assertIn("| %s |" % correction_id, self.text)

    def test_offline_ambiguities_are_recorded_not_guessed(self):
        for token in ("G-H", "U-10", "U-12"):
            self.assertIn(token, self.text)


if __name__ == "__main__":
    unittest.main()
