"""Regression tests for the gate CLI failure path.

A failed V1..V8 gate is STOP: no O1 ranking may be generated or written,
the diagnostic evidence is preserved, the exit code is nonzero, and a stale
o1-results.json from an earlier run must not keep looking valid. The frozen
loaders are stubbed, so these tests run without the external Atlas snapshot.
"""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from holmes import cli


def _gate_result(overall):
    return {
        "gate": "V1-V8 (team-comp spec section 6.2)",
        "gate_version": "1",
        "constants_sha256": "0" * 64,
        "overall": overall,
        "stop": overall != "PASS",
        "results": [
            {
                "id": "V1",
                "verdict": overall,
                "arithmetic": "synthetic result for the CLI regression test",
                "detail": {},
            }
        ],
    }


class _FakeAtlas:
    def inputs(self):
        return []


class GateCliTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = self._dir.name
        self.config_path = os.path.join(self.root, "config.json")
        self.roster_path = os.path.join(self.root, "roster.json")
        self.out_dir = os.path.join(self.root, "evidence")
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump({"roster_path": self.roster_path}, fh)
        with open(self.roster_path, "w", encoding="utf-8") as fh:
            fh.write("{}\n")
        self.config = {"roster_path": self.roster_path}

    def _run_gate_cli(self, overall):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), mock.patch.object(
            cli, "_load_everything", return_value=(self.config, _FakeAtlas(), [])
        ), mock.patch.object(
            cli.gate_mod, "run_gate", return_value=_gate_result(overall)
        ), mock.patch.object(
            cli, "compute_run", return_value={"synthetic": "ranking"}
        ) as compute:
            exit_code = cli.main(
                ["gate", "--config", self.config_path, "--out-dir", self.out_dir]
            )
        return exit_code, compute, stdout.getvalue()

    def _read(self, name, mode="r"):
        with open(os.path.join(self.out_dir, name), mode) as fh:
            return fh.read()

    def test_failed_gate_writes_no_rankings_and_exits_nonzero(self):
        os.makedirs(self.out_dir)
        stale = b'{"ranking": "from an earlier run"}\n'
        with open(os.path.join(self.out_dir, "o1-results.json"), "wb") as fh:
            fh.write(stale)

        exit_code, compute, stdout = self._run_gate_cli("FAIL")

        self.assertEqual(exit_code, 1)
        compute.assert_not_called()
        self.assertIn("WITHHELD", stdout)
        # No rankings under the current name...
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        # ...and the stale bytes are preserved under an explicitly non-current name.
        self.assertEqual(self._read("o1-results.superseded.json", "rb"), stale)
        # Diagnostic evidence is preserved.
        self.assertEqual(json.loads(self._read("gate-results.json"))["overall"], "FAIL")
        for name in ("gate-constants.json", "inputs.csv", "gate-summary.md"):
            self.assertTrue(os.path.exists(os.path.join(self.out_dir, name)), name)
        self.assertIn("Rankings WITHHELD", self._read("gate-summary.md"))
        manifest = self._read("manifest.csv")
        self.assertNotIn("o1-results.json", manifest)
        for name in ("gate-constants.json", "inputs.csv", "gate-results.json", "gate-summary.md"):
            self.assertIn(name + ",", manifest)

    def test_failed_gate_without_stale_rankings_leaves_none_behind(self):
        exit_code, compute, _ = self._run_gate_cli("FAIL")

        self.assertEqual(exit_code, 1)
        compute.assert_not_called()
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.superseded.json")))

    def test_repeated_failures_preserve_every_superseded_ranking(self):
        os.makedirs(self.out_dir)
        contents = [
            b'{"ranking": "failed run 1"}\n',
            b'{"ranking": "failed run 2"}\n',
            b'{"ranking": "failed run 3"}\n',
        ]
        for content in contents:
            with open(os.path.join(self.out_dir, "o1-results.json"), "wb") as fh:
                fh.write(content)
            exit_code, compute, _ = self._run_gate_cli("FAIL")
            self.assertEqual(exit_code, 1)
            compute.assert_not_called()
            # o1-results.json is absent after every failed gate...
            self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        # ...and no earlier superseded ranking was overwritten.
        self.assertEqual(self._read("o1-results.superseded.json", "rb"), contents[0])
        self.assertEqual(self._read("o1-results.superseded.1.json", "rb"), contents[1])
        self.assertEqual(self._read("o1-results.superseded.2.json", "rb"), contents[2])

    def test_existing_superseded_files_are_never_overwritten(self):
        os.makedirs(self.out_dir)
        existing = {
            "o1-results.superseded.json": b"earlier failure 1\n",
            "o1-results.superseded.1.json": b"earlier failure 2\n",
        }
        for name, content in existing.items():
            with open(os.path.join(self.out_dir, name), "wb") as fh:
                fh.write(content)
        with open(os.path.join(self.out_dir, "o1-results.json"), "wb") as fh:
            fh.write(b"new stale ranking\n")

        exit_code, compute, _ = self._run_gate_cli("FAIL")

        self.assertEqual(exit_code, 1)
        compute.assert_not_called()
        for name, content in existing.items():
            self.assertEqual(self._read(name, "rb"), content, name)
        self.assertEqual(
            self._read("o1-results.superseded.2.json", "rb"), b"new stale ranking\n"
        )
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))

    def test_passing_gate_still_writes_rankings_and_exits_zero(self):
        exit_code, compute, stdout = self._run_gate_cli("PASS")

        self.assertEqual(exit_code, 0)
        compute.assert_called_once()
        self.assertNotIn("WITHHELD", stdout)
        self.assertEqual(json.loads(self._read("o1-results.json")), {"synthetic": "ranking"})
        self.assertIn("o1-results.json,", self._read("manifest.csv"))
        self.assertNotIn("Rankings WITHHELD", self._read("gate-summary.md"))


if __name__ == "__main__":
    unittest.main()
