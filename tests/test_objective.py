"""O1 objective tests: single objective, refusal of weights, determinism."""

import json
import os
import unittest

from holmes.config import load_config, validate_config
from holmes.objective import UnsupportedObjective, check_objective, rank, score_composition
from holmes.model import EnemyScenario

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(REPO_ROOT, "config", "example.json")


def _data_available():
    if not os.path.exists(CONFIG_PATH):
        return False
    try:
        return not validate_config(load_config(CONFIG_PATH))
    except Exception:
        return False


class TestObjectiveChoices(unittest.TestCase):
    def test_o1_accepted(self):
        self.assertEqual(check_objective({"objective": "O1"}), "O1")

    def test_other_objective_refused(self):
        for objective in ("O2", "O3", "O4", "O5", None, "weighted"):
            with self.assertRaises(UnsupportedObjective):
                check_objective({"objective": objective})

    def test_weights_refused(self):
        with self.assertRaises(UnsupportedObjective):
            check_objective({"objective": "O1", "weights": {"O1": 0.5, "O3": 0.5}})


@unittest.skipUnless(_data_available(), "frozen Atlas snapshot not available on this host")
class TestO1OnFrozenData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from holmes.atlas import AtlasSnapshot

        config = load_config(CONFIG_PATH)
        frozen = config["frozen_data"]
        cls.config = config
        cls.atlas = AtlasSnapshot(
            constants_dir=frozen["atlas_constants_dir"],
            servant_dir=frozen["servant_nice_dir"],
            quest_dir=frozen["quest_nice_dir"],
            ce_dir=frozen["ce_dir"],
            facts_tsv=frozen["mechanics_facts_tsv"],
        )
        from holmes.roster import load_roster

        cls.roster = load_roster(config["roster_path"], cls.atlas)

    def _party(self, labels):
        from holmes.roster import party_by_labels

        return party_by_labels(self.roster, labels)

    def test_result_is_deterministic_and_complete(self):
        party = self._party(["Nemo", "Nemo Santa", "Nemo Noah"])
        scenario = EnemyScenario("W3-BERSERKER", "berserker", "human", "test")
        first = score_composition("C@S", party, scenario, self.atlas).as_dict()
        second = score_composition("C@S", party, scenario, self.atlas).as_dict()
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(first["verdict"], "PASS")
        self.assertEqual(first["objective"], "O1")
        self.assertIsNotNone(first["o1"])
        self.assertEqual(sorted(first["hard_limits"]), ["L-%d" % i for i in range(1, 9)])
        self.assertEqual(len(first["deck"]), 15)

    def test_per_servant_main_shares_sum_to_main_term(self):
        party = self._party(["Nemo", "Nemo Santa", "Nemo Noah"])
        scenario = EnemyScenario("W3-BERSERKER", "berserker", "human", "test")
        result = score_composition("C@S", party, scenario, self.atlas)
        share = sum(row["main_term_share"] for row in result.per_servant)
        self.assertAlmostEqual(share, result.o1["main_term_mean_random"], places=1)
        chain_share = sum(row["chain_term_share"] for row in result.per_servant)
        self.assertAlmostEqual(chain_share, result.o1["chain_term"], places=1)

    def test_rank_orders_by_o1_mean_descending(self):
        party = self._party(["Nemo", "Nemo Santa", "Nemo Noah"])
        other = self._party(["Nemo", "Nemo Santa", "Yamato Takeru"])
        scenario = EnemyScenario("W3-BERSERKER", "berserker", "human", "test")
        results = rank(
            [
                score_composition("A", party, scenario, self.atlas),
                score_composition("B", other, scenario, self.atlas),
            ]
        )
        means = [r.o1["mean"] for r in results]
        self.assertEqual(means, sorted(means, reverse=True))

    def test_unknown_class_yields_unknown_verdict(self):
        party = self._party(["Nemo", "Nemo Santa", "Nemo Noah"])
        scenario = EnemyScenario("BAD", "notAClass", "human", "test")
        result = score_composition("C@S", party, scenario, self.atlas)
        self.assertEqual(result.verdict, "UNKNOWN")
        self.assertIsNone(result.o1)


if __name__ == "__main__":
    unittest.main()
