"""Regression tests for the gate CLI failure path.

A failed V1..V8 gate is STOP: no O1 ranking may be generated or written,
the diagnostic evidence is preserved, the exit code is nonzero, and a stale
o1-results.json from an earlier run must not keep looking valid. An
INTERRUPTED attempt (input-loading error, gate exception, writing failure)
must retire the previous bundle the same way and record the failure. The
frozen loaders are stubbed, so these tests run without the external Atlas
snapshot.
"""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from holmes import cli
from holmes.errors import InputError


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

    def _write_previous_bundle(self):
        os.makedirs(self.out_dir)
        bundle = {
            "gate-constants.json": b'{"gate_version": "1"}\n',
            "inputs.csv": b"role,path,bytes,sha256,pinned\n",
            "o1-results.json": b'{"ranking": "previous pass"}\n',
            "gate-results.json": b'{"overall": "PASS", "stop": false}\n',
            "gate-summary.md": b"# previous PASS\n",
            "manifest.csv": b"file,bytes,sha256\n",
        }
        for name, content in bundle.items():
            with open(os.path.join(self.out_dir, name), "wb") as fh:
                fh.write(content)
        return bundle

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

    def test_expected_input_error_is_reported_and_recorded(self):
        self._write_previous_bundle()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
            cli, "_load_everything", side_effect=InputError("synthetic bad input")
        ):
            exit_code = cli.main(
                ["gate", "--config", self.config_path, "--out-dir", self.out_dir]
            )

        self.assertEqual(exit_code, 1)
        self.assertIn("holmes: error: synthetic bad input", stderr.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        record = json.loads(self._read("gate-attempt-failed.json"))
        self.assertEqual(record["stage"], "input loading")

    def test_unexpected_value_error_keeps_traceback_and_records(self):
        self._write_previous_bundle()
        with self.assertRaises(ValueError), contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
            cli, "_load_everything", return_value=(self.config, _FakeAtlas(), [])
        ), mock.patch.object(
            cli.gate_mod, "run_gate", side_effect=ValueError("unexpected programming bug")
        ):
            cli.main(["gate", "--config", self.config_path, "--out-dir", self.out_dir])

        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        record = json.loads(self._read("gate-attempt-failed.json"))
        self.assertEqual(record["stage"], "validation gate")
        self.assertEqual(record["error_type"], "ValueError")

    def test_passing_gate_still_writes_rankings_and_exits_zero(self):
        exit_code, compute, stdout = self._run_gate_cli("PASS")

        self.assertEqual(exit_code, 0)
        compute.assert_called_once()
        self.assertNotIn("WITHHELD", stdout)
        self.assertEqual(json.loads(self._read("o1-results.json")), {"synthetic": "ranking"})
        self.assertIn("o1-results.json,", self._read("manifest.csv"))
        self.assertNotIn("Rankings WITHHELD", self._read("gate-summary.md"))


    def test_input_loading_error_retires_previous_bundle(self):
        previous = self._write_previous_bundle()
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
            cli, "_load_everything", side_effect=SystemExit("config invalid: synthetic")
        ):
            cli.main(["gate", "--config", self.config_path, "--out-dir", self.out_dir])

        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "manifest.csv")))
        self.assertEqual(self._read("o1-results.superseded.json", "rb"), previous["o1-results.json"])
        self.assertEqual(self._read("manifest.superseded.csv", "rb"), previous["manifest.csv"])
        record = json.loads(self._read("gate-attempt-failed.json"))
        self.assertEqual(record["stage"], "input loading")
        self.assertEqual(record["error_type"], "SystemExit")
        self.assertFalse(record["current_bundle"])
        self.assertIn(
            {
                "original": "o1-results.json",
                "preserved": "o1-results.superseded.json",
                "source": "previous bundle",
            },
            record["preserved_files"],
        )

    def test_gate_exception_retires_previous_bundle(self):
        previous = self._write_previous_bundle()
        with self.assertRaises(RuntimeError), contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
            cli, "_load_everything", return_value=(self.config, _FakeAtlas(), [])
        ), mock.patch.object(
            cli.gate_mod, "run_gate", side_effect=RuntimeError("synthetic gate crash")
        ):
            cli.main(["gate", "--config", self.config_path, "--out-dir", self.out_dir])

        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        self.assertEqual(self._read("o1-results.superseded.json", "rb"), previous["o1-results.json"])
        # The constants written by the aborted attempt are retired as well.
        self.assertTrue(os.path.exists(os.path.join(self.out_dir, "gate-constants.superseded.json")))
        self.assertTrue(os.path.exists(os.path.join(self.out_dir, "gate-constants.superseded.1.json")))
        record = json.loads(self._read("gate-attempt-failed.json"))
        self.assertEqual(record["stage"], "validation gate")
        self.assertEqual(record["error_type"], "RuntimeError")

        # A later successful run retires the failure record and writes a
        # complete bundle again.
        exit_code, _, _ = self._run_gate_cli("PASS")
        self.assertEqual(exit_code, 0)
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "gate-attempt-failed.json")))
        self.assertTrue(os.path.exists(os.path.join(self.out_dir, "gate-attempt-failed.superseded.json")))
        self.assertTrue(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))

    def test_interrupted_evidence_writing_retires_partial_bundle(self):
        previous = self._write_previous_bundle()
        real_write = cli._write_text

        def flaky_write(path, text):
            if os.path.basename(path) == "gate-results.json":
                raise OSError("synthetic disk failure")
            return real_write(path, text)

        with self.assertRaises(OSError), contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
            cli, "_load_everything", return_value=(self.config, _FakeAtlas(), [])
        ), mock.patch.object(
            cli.gate_mod, "run_gate", return_value=_gate_result("PASS")
        ), mock.patch.object(
            cli, "compute_run", return_value={"synthetic": "ranking"}
        ), mock.patch.object(cli, "_write_text", side_effect=flaky_write):
            cli.main(["gate", "--config", self.config_path, "--out-dir", self.out_dir])

        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))
        self.assertEqual(self._read("o1-results.superseded.json", "rb"), previous["o1-results.json"])
        # The fresh ranking written before the interruption is preserved too,
        # but no longer under the current name.
        self.assertEqual(
            json.loads(self._read("o1-results.superseded.1.json", "rb")),
            {"synthetic": "ranking"},
        )
        record = json.loads(self._read("gate-attempt-failed.json"))
        self.assertEqual(record["stage"], "evidence writing")
        self.assertEqual(record["error_type"], "OSError")
        # Both the previous bundle's ranking and the partial attempt's ranking
        # are recorded, with their own preserved names.
        preserved = record["preserved_files"]
        self.assertIn(
            {
                "original": "o1-results.json",
                "preserved": "o1-results.superseded.json",
                "source": "previous bundle",
            },
            preserved,
        )
        self.assertIn(
            {
                "original": "o1-results.json",
                "preserved": "o1-results.superseded.1.json",
                "source": "interrupted attempt",
            },
            preserved,
        )


    def test_cleanup_failure_is_recorded_not_dropped(self):
        self._write_previous_bundle()
        real_supersede = cli._supersede_file
        calls = {"o1-results.json": 0}

        def flaky_supersede(path):
            name = os.path.basename(path)
            if name == "o1-results.json":
                calls[name] += 1
                if calls[name] == 2:  # the interrupted attempt's fresh ranking
                    raise OSError("synthetic move failure")
            return real_supersede(path)

        real_write = cli._write_text

        def flaky_write(path, text):
            if os.path.basename(path) == "gate-results.json":
                raise OSError("synthetic disk failure")
            return real_write(path, text)

        with self.assertRaises(OSError), contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
            cli, "_load_everything", return_value=(self.config, _FakeAtlas(), [])
        ), mock.patch.object(
            cli.gate_mod, "run_gate", return_value=_gate_result("PASS")
        ), mock.patch.object(
            cli, "compute_run", return_value={"synthetic": "ranking"}
        ), mock.patch.object(
            cli, "_write_text", side_effect=flaky_write
        ), mock.patch.object(
            cli, "_supersede_file", side_effect=flaky_supersede
        ):
            cli.main(["gate", "--config", self.config_path, "--out-dir", self.out_dir])

        record = json.loads(self._read("gate-attempt-failed.json"))
        failures = [entry for entry in record["preserved_files"] if entry.get("error")]
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["original"], "o1-results.json")
        self.assertIsNone(failures[0]["preserved"])
        self.assertEqual(failures[0]["source"], "interrupted attempt")
        self.assertIn("synthetic move failure", failures[0]["error"])
        # The file that could not be moved is still there, and the record says so.
        self.assertTrue(os.path.exists(os.path.join(self.out_dir, "o1-results.json")))


if __name__ == "__main__":
    unittest.main()
