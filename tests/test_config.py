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

    def test_empty_parties_rejected(self):
        bad = dict(self.config)
        bad["parties"] = []
        self.assertTrue(any("parties is empty" in p for p in validate_config(bad)))

    def test_empty_scenarios_rejected(self):
        bad = dict(self.config)
        bad["scenarios"] = []
        self.assertTrue(any("scenarios is empty" in p for p in validate_config(bad)))

    def test_duplicate_party_id_rejected(self):
        bad = dict(self.config)
        bad["parties"] = [
            {"id": "P", "servants": ["a", "b", "c"]},
            {"id": "P", "servants": ["d", "e", "f"]},
        ]
        self.assertTrue(
            any("declared more than once" in p and "'P'" in p for p in validate_config(bad))
        )

    def test_duplicate_scenario_id_rejected(self):
        bad = dict(self.config)
        bad["scenarios"] = [
            {"id": "S", "enemy_class": "saber"},
            {"id": "S", "enemy_class": "archer"},
        ]
        self.assertTrue(
            any("declared more than once" in p and "'S'" in p for p in validate_config(bad))
        )

    def test_non_object_entries_rejected(self):
        bad = dict(self.config)
        bad["parties"] = ["not-a-party"]
        bad["scenarios"] = [42]
        problems = validate_config(bad)
        self.assertTrue(any("party 0 must be an object" in p for p in problems))
        self.assertTrue(any("scenario 0 must be an object" in p for p in problems))

    def test_missing_ids_rejected(self):
        bad = dict(self.config)
        bad["parties"] = [{"servants": ["a", "b", "c"]}]
        bad["scenarios"] = [{"enemy_class": "saber"}]
        problems = validate_config(bad)
        self.assertTrue(any("party 0 must declare a non-empty string id" in p for p in problems))
        self.assertTrue(any("scenario 0 must declare a non-empty string id" in p for p in problems))

    def test_non_string_paths_rejected(self):
        bad = dict(self.config)
        bad["roster_path"] = 5
        bad["frozen_data"] = dict(self.config["frozen_data"])
        bad["frozen_data"]["ce_dir"] = 5
        problems = validate_config(bad)
        self.assertTrue(any("roster_path must be a string" in p for p in problems))
        self.assertTrue(any("frozen_data.ce_dir must be a string" in p for p in problems))

    def test_party_servants_must_be_strings(self):
        bad = dict(self.config)
        bad["parties"] = [{"id": "P", "servants": ["a", 2, "c"]}]
        self.assertTrue(
            any("servants must be non-empty roster labels" in p for p in validate_config(bad))
        )

    def test_scenario_attribute_type_checked(self):
        bad = dict(self.config)
        bad["scenarios"] = [{"id": "S", "enemy_class": "saber", "enemy_attribute": 5}]
        self.assertTrue(
            any("enemy_attribute must be a string or null" in p for p in validate_config(bad))
        )

    def test_at_sign_in_ids_rejected_because_composition_ids_collide(self):
        # "A@B" + "C" and "A" + "B@C" both format as the composition id "A@B@C".
        self.assertEqual("%s@%s" % ("A@B", "C"), "%s@%s" % ("A", "B@C"))
        bad = dict(self.config)
        bad["parties"] = [
            {"id": "A@B", "servants": ["a", "b", "c"]},
            {"id": "C", "servants": ["d", "e", "f"]},
        ]
        bad["scenarios"] = [
            {"id": "C", "enemy_class": "saber"},
            {"id": "B@C", "enemy_class": "archer"},
        ]
        problems = validate_config(bad)
        self.assertTrue(any("@" in problem for problem in problems), problems)

    def test_falsey_roster_path_rejected(self):
        for value in (None, "", 0):
            bad = dict(self.config)
            bad["roster_path"] = value
            problems = validate_config(bad)
            self.assertTrue(
                any("roster_path" in problem for problem in problems),
                "roster_path %r was not rejected: %s" % (value, problems),
            )

    def test_non_object_config_rejected(self):
        self.assertTrue(validate_config(["not", "an", "object"]))

    def test_load_config_raises_the_dedicated_input_error(self):
        from holmes.config import load_config
        from holmes.errors import InputError

        path = os.path.join(self._tmp.name, "not-json.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with self.assertRaises(InputError):
            load_config(path)

    def test_load_config_rejects_non_object_root(self):
        from holmes.config import load_config

        path = os.path.join(self._tmp.name, "list-config.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("[]")
        with self.assertRaises(ValueError) as caught:
            load_config(path)
        self.assertIn("JSON object", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
