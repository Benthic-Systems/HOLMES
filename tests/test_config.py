"""Config validation tests: the offline-only gate and required declarations.

HOLMES is a planner, not a driver: a config that declares any device/adb/VM
key is rejected rather than ignored, offline consent is mandatory, and every
frozen input path must exist. These tests use temporary dummy paths, so they
need no frozen Atlas data.
"""

import os
import tempfile
import unittest

from holmes.config import (
    FORBIDDEN_KEYS,
    FROZEN_DATA_KEYS,
    validate_config,
)


class TestConfigValidation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = self._tmp.name
        frozen = {}
        for key in FROZEN_DATA_KEYS:
            path = os.path.join(root, key)
            if key == "mechanics_facts_tsv":
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write("")
            else:
                os.makedirs(path)
            frozen[key] = path
        roster_path = os.path.join(root, "roster.json")
        with open(roster_path, "w", encoding="utf-8") as fh:
            fh.write("{}")
        self.config = {
            "objective": "O1",
            "consent_offline_only": True,
            "roster_path": roster_path,
            "frozen_data": frozen,
            "parties": [{"id": "P", "servants": ["a", "b", "c"]}],
            "scenarios": [{"id": "S", "enemy_class": "saber"}],
        }

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_config_has_no_problems(self):
        self.assertEqual(validate_config(self.config), [])

    def test_forbidden_device_keys_rejected(self):
        for key in FORBIDDEN_KEYS:
            bad = dict(self.config)
            bad[key] = "anything"
            problems = validate_config(bad)
            self.assertTrue(
                any("not allowed" in problem for problem in problems),
                "%s was not rejected: %s" % (key, problems),
            )

    def test_offline_consent_is_mandatory(self):
        bad = dict(self.config)
        bad["consent_offline_only"] = False
        self.assertTrue(any("consent_offline_only" in p for p in validate_config(bad)))

    def test_missing_frozen_input_reported(self):
        bad = dict(self.config)
        bad["frozen_data"] = dict(self.config["frozen_data"])
        del bad["frozen_data"]["ce_dir"]
        self.assertTrue(any("ce_dir" in p for p in validate_config(bad)))

    def test_non_o1_objective_reported(self):
        bad = dict(self.config)
        bad["objective"] = "O2"
        self.assertTrue(any("only O1" in p for p in validate_config(bad)))

    def test_weighted_sum_rejected(self):
        bad = dict(self.config)
        bad["weighted_sum"] = True
        self.assertTrue(any("weighted_sum" in p for p in validate_config(bad)))

    def test_weights_rejected(self):
        bad = dict(self.config)
        bad["weights"] = {"O1": 0.5, "O3": 0.5}
        self.assertTrue(any("weights" in p for p in validate_config(bad)))

    def test_party_must_declare_three_servants(self):
        bad = dict(self.config)
        bad["parties"] = [{"id": "P", "servants": ["a", "b"]}]
        self.assertTrue(any("exactly 3" in p for p in validate_config(bad)))


if __name__ == "__main__":
    unittest.main()
