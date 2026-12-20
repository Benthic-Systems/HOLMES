"""CLI boundary error reporting for expected input errors.

Malformed JSON, invalid roster fields and invalid configuration values must
produce one concise stderr line and exit code 1, while unexpected exceptions
keep their traceback. Synthetic only: no frozen Atlas snapshot is needed.
"""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from holmes import cli


class _FakeAtlas:
    """Minimal Atlas stand-in for roster joining and label resolution."""

    def servant(self, svt_id):
        return {
            "cards": [1, 2, 1, 2, 1],
            "className": "rider",
            "attribute": "sky",
            "collectionNo": svt_id,
        }


class CliErrorReportingTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = self._tmp.name
        self.frozen = {}
        for key in ("atlas_constants_dir", "servant_nice_dir", "quest_nice_dir", "ce_dir"):
            self.frozen[key] = os.path.join(self.root, key)
            os.makedirs(self.frozen[key])
        self.frozen["mechanics_facts_tsv"] = os.path.join(self.root, "facts.tsv")
        with open(self.frozen["mechanics_facts_tsv"], "w", encoding="utf-8"):
            pass
        self.roster_path = os.path.join(self.root, "roster.json")
        self._write_roster(
            [
                {"label": "A", "svt_id": 403700, "atk_displayed": 1, "hp_displayed": 2},
                {"label": "B", "svt_id": 405300, "atk_displayed": 1, "hp_displayed": 2},
                {"label": "C", "svt_id": 405700, "atk_displayed": 1, "hp_displayed": 2},
            ]
        )
        self.config_path = os.path.join(self.root, "config.json")
        self._write_config()

    def _write_roster(self, servants):
        with open(self.roster_path, "w", encoding="utf-8") as fh:
            json.dump({"account_id_recorded": False, "servants": servants}, fh)

    def _write_config(self, **overrides):
        config = {
            "objective": "O1",
            "consent_offline_only": True,
            "roster_path": self.roster_path,
            "frozen_data": self.frozen,
            "parties": [{"id": "P", "servants": ["A", "B", "C"]}],
            "scenarios": [{"id": "S", "enemy_class": "saber"}],
        }
        config.update(overrides)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(config, fh)
        return config

    def _main(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = cli.main(argv)
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def _run(self):
        return self._main(["run", "--config", self.config_path])

    def test_missing_config_file_is_reported(self):
        exit_code, _, stderr = self._main(
            ["run", "--config", os.path.join(self.root, "missing.json")]
        )
        self.assertEqual(exit_code, 1)
        self.assertIn("cannot read config", stderr)
        self.assertIn("No such file", stderr)

    def test_malformed_json_config_names_the_file(self):
        path = os.path.join(self.root, "bad.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        exit_code, _, stderr = self._main(["run", "--config", path])
        self.assertEqual(exit_code, 1)
        self.assertIn("config %s is not valid JSON" % path, stderr)

    def test_malformed_json_roster_names_the_file(self):
        with open(self.roster_path, "w", encoding="utf-8") as fh:
            fh.write("{bad")
        exit_code, _, stderr = self._run()
        self.assertEqual(exit_code, 1)
        self.assertIn("roster %s is not valid JSON" % self.roster_path, stderr)

    def test_invalid_roster_field_is_reported(self):
        self._write_roster([{"label": "A", "svt_id": 403700}])
        exit_code, _, stderr = self._run()
        self.assertEqual(exit_code, 1)
        self.assertIn("atk_displayed", stderr)

    def test_missing_party_label_is_reported(self):
        self._write_config(parties=[{"id": "P", "servants": ["A", "B", "Missing"]}])
        with mock.patch.object(cli, "_build_atlas", return_value=_FakeAtlas()):
            exit_code, _, stderr = self._run()
        self.assertEqual(exit_code, 1)
        self.assertIn("no servant labelled", stderr)

    def test_undeclared_objective_is_reported(self):
        self._write_config(objective=None)
        exit_code, _, stderr = self._run()
        self.assertEqual(exit_code, 1)
        self.assertIn("only O1", stderr)

    def test_invalid_config_values_still_stop_with_their_message(self):
        self._write_config(parties=[])
        with self.assertRaises(SystemExit) as caught:
            self._run()
        self.assertIn("parties is empty", str(caught.exception.code))

    def test_unexpected_exception_keeps_its_traceback(self):
        with mock.patch.object(cli, "_build_atlas", side_effect=RuntimeError("unexpected boom")):
            with self.assertRaises(RuntimeError):
                self._run()

    def test_unexpected_value_error_keeps_its_traceback(self):
        # A plain ValueError is not an input error: it must not be swallowed
        # by the CLI boundary as if the user's file were wrong.
        with mock.patch.object(
            cli, "_load_everything", return_value=({"roster_path": "unused"}, object(), [])
        ), mock.patch.object(
            cli, "compute_run", side_effect=ValueError("unexpected programming bug")
        ):
            with self.assertRaises(ValueError):
                self._run()

    def test_invalid_utf8_config_names_the_file(self):
        path = os.path.join(self.root, "bad-utf8.json")
        with open(path, "wb") as fh:
            fh.write(b"\xff\xfe{")
        exit_code, _, stderr = self._main(["run", "--config", path])
        self.assertEqual(exit_code, 1)
        self.assertIn("config %s is not valid UTF-8" % path, stderr)

    def test_invalid_utf8_roster_names_the_file(self):
        with open(self.roster_path, "wb") as fh:
            fh.write(b"\xff\xfe{")
        exit_code, _, stderr = self._run()
        self.assertEqual(exit_code, 1)
        self.assertIn("roster %s is not valid UTF-8" % self.roster_path, stderr)


if __name__ == "__main__":
    unittest.main()
