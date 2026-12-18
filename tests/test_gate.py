"""End-to-end validation-gate test on the frozen inputs.

Skipped when the frozen Atlas snapshot is not present on this host. The
gate itself is hosted in holmes.gate; its verdicts are also recorded in the
Phase 1 evidence bundle, never patched to pass.
"""

import os
import unittest

from holmes.config import load_config, validate_config
from tests import support

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.environ.get("HOLMES_CONFIG") or os.path.join(REPO_ROOT, "config", "example.json")


def _data_available():
    if not os.path.exists(CONFIG_PATH):
        return False
    try:
        return not validate_config(load_config(CONFIG_PATH))
    except Exception:
        return False


class TestGateConstantsArePredeclared(unittest.TestCase):
    def test_constants_sha256_is_pinned(self):
        # The predeclared gate constants are never retuned. A change must be
        # declared in a new dated record with a new hash, never patched to pass.
        from holmes.gate import gate_constants_sha256

        self.assertEqual(
            gate_constants_sha256(),
            "812124954F67DBF28ED60BBE1616FD89387005DE243B793CE4F0F480A3AF7B39",
            "gate constants changed: declare the change in a new dated record; never retune",
        )


@support.requires_frozen_data(_data_available(), "frozen Atlas snapshot not available on this host")
class TestGate(unittest.TestCase):
    def test_v1_to_v8_zero_divergence(self):
        from holmes.atlas import AtlasSnapshot
        from holmes.gate import run_gate

        config = load_config(CONFIG_PATH)
        frozen = config["frozen_data"]
        atlas = AtlasSnapshot(
            constants_dir=frozen["atlas_constants_dir"],
            servant_dir=frozen["servant_nice_dir"],
            quest_dir=frozen["quest_nice_dir"],
            ce_dir=frozen["ce_dir"],
            facts_tsv=frozen["mechanics_facts_tsv"],
        )
        result = run_gate(atlas, os.path.abspath(CONFIG_PATH))
        verdicts = {row["id"]: row["verdict"] for row in result["results"]}
        self.assertEqual(
            verdicts,
            {"V%d" % i: "PASS" for i in range(1, 9)},
            result,
        )
        self.assertEqual(result["overall"], "PASS")
        self.assertFalse(result["stop"])

    def test_constants_are_predeclared_and_stable(self):
        from holmes.gate import GATE_CONSTANTS, constants_canonical_json, gate_constants_sha256

        first = gate_constants_sha256()
        second = gate_constants_sha256()
        self.assertEqual(first, second)
        self.assertIn("v8", GATE_CONSTANTS)
        self.assertEqual(GATE_CONSTANTS["tolerance"], 0)
        self.assertTrue(constants_canonical_json().startswith("{"))


if __name__ == "__main__":
    unittest.main()
