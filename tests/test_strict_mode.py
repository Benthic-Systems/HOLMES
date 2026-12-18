"""Regression tests for tests.support: frozen-data gating and STRICT mode.

Default mode: missing frozen data -> SKIP (convenient for development).
Strict mode (HOLMES_STRICT=1): missing frozen data -> FAIL, so a verification
run can never pass by skipping the V1..V8 gate. The end-to-end tests run the
real tests.test_gate module as a subprocess with a config that has no frozen
data, once without and once with strict mode.
"""

import os
import subprocess
import sys
import unittest
from unittest import mock

from tests import support

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestStrictModeParsing(unittest.TestCase):
    def test_strict_mode_off_when_unset(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(support.STRICT_ENV, None)
            self.assertFalse(support.strict_mode())

    def test_strict_mode_truthy_values(self):
        for value in ("1", "true", "YES", "on"):
            with mock.patch.dict(os.environ, {support.STRICT_ENV: value}):
                self.assertTrue(support.strict_mode(), value)

    def test_strict_mode_falsy_values(self):
        for value in ("", "0", "false", "no", "off"):
            with mock.patch.dict(os.environ, {support.STRICT_ENV: value}):
                self.assertFalse(support.strict_mode(), value)


def _run_probe_class(strict):
    """Decorate a probe TestCase under the given mode and run it."""
    env = {support.STRICT_ENV: "1"} if strict else {}
    with mock.patch.dict(os.environ, env, clear=False):
        if not strict:
            os.environ.pop(support.STRICT_ENV, None)

        @support.requires_frozen_data(False, "frozen data missing (test double)")
        class Probe(unittest.TestCase):
            def test_probe(self):
                self.assertTrue(True)

        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(Probe).run(result)
        return result


class TestRequiresFrozenDataBehavior(unittest.TestCase):
    def test_missing_data_is_skipped_by_default(self):
        result = _run_probe_class(strict=False)
        self.assertEqual((len(result.skipped), len(result.failures), len(result.errors)), (1, 0, 0))

    def test_missing_data_fails_in_strict_mode(self):
        result = _run_probe_class(strict=True)
        self.assertEqual((len(result.skipped), len(result.failures), len(result.errors)), (0, 1, 0))
        self.assertIn("strict mode", result.failures[0][1])

    def test_available_data_runs_in_both_modes(self):
        for strict in (False, True):
            env = {support.STRICT_ENV: "1"} if strict else {}
            with mock.patch.dict(os.environ, env, clear=False):
                if not strict:
                    os.environ.pop(support.STRICT_ENV, None)

                @support.requires_frozen_data(True, "never used")
                class Probe(unittest.TestCase):
                    def test_probe(self):
                        self.assertTrue(True)

                result = unittest.TestResult()
                unittest.defaultTestLoader.loadTestsFromTestCase(Probe).run(result)
                self.assertEqual(
                    (len(result.skipped), len(result.failures), len(result.errors)),
                    (0, 0, 0),
                    strict,
                )


class TestStrictModeEndToEnd(unittest.TestCase):
    """The real test_gate module, run as a subprocess with no frozen data."""

    def _run_gate_module(self, strict):
        env = dict(os.environ)
        env["HOLMES_CONFIG"] = os.path.join(REPO_ROOT, "config", "does-not-exist.json")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        if strict:
            env[support.STRICT_ENV] = "1"
        else:
            env.pop(support.STRICT_ENV, None)
        return subprocess.run(
            [sys.executable, "-m", "unittest", "tests.test_gate"],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )

    def test_without_strict_missing_data_exits_zero_by_skipping(self):
        proc = self._run_gate_module(strict=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("skipped", proc.stderr)

    def test_strict_mode_turns_the_skips_into_failures(self):
        proc = self._run_gate_module(strict=True)
        self.assertNotEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("strict mode", proc.stderr)
        self.assertIn("FAILED", proc.stderr)


if __name__ == "__main__":
    unittest.main()
