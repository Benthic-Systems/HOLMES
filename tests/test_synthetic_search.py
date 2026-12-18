"""Tests for the ISOLATED NON-PRODUCTION synthetic search experiment.

Nothing here activates Phase 2: no real export, no SAINTGRAPH data, no CE
inventory, no device. The production search/ranking/gate code is not used for
the experiment's control flow (only the O1 arithmetic is used read-only for
scoring).
"""

import unittest
from itertools import combinations

from holmes import damage
from holmes.model import EnemyScenario
from tests import synthetic_search as experiment
from tests.synthetic_atlas import SyntheticAtlas

ENEMY = EnemyScenario("SYN-BERSERKER", "berserker", "human", "synthetic")


def _roster():
    return experiment.make_roster(
        [
            experiment.make_entry(1001, 12000, "rider", "sky", ("arts", "arts", "buster", "quick", "buster"), cost=3),
            experiment.make_entry(1002, 9000, "archer", "human", ("buster", "buster", "arts", "quick", "quick"), cost=2),
            experiment.make_entry(1003, 15000, "berserker", "star", ("arts", "quick", "buster", "arts", "quick"), cost=4),
            experiment.make_entry(1004, 10000, "saber", "earth", ("arts", "buster", "buster", "quick", "quick"), cost=1),
            experiment.make_entry(1005, 11000, "caster", "sky", ("arts", "arts", "arts", "buster", "quick"), cost=2),
            experiment.make_entry(1006, 13000, "lancer", "human", ("buster", "arts", "arts", "quick", "buster"), cost=3),
        ]
    )


class TestSyntheticSearchExperiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = SyntheticAtlas()
        cls.roster = _roster()

    def test_servant_main_sums_to_the_main_term(self):
        # The prune bound's per-servant term is exactly additive.
        for party in combinations(self.roster, 3):
            expected = sum(experiment.servant_main(self.atlas, entry, ENEMY) for entry in party)
            self.assertAlmostEqual(
                damage.main_term(self.atlas, party, ENEMY, 1.0), expected, places=9
            )

    def test_pruned_matches_exhaustive(self):
        for k in (1, 2, 3, 10):
            for constraints in (
                {},
                {"max_cost": 6},
                {"required_class": "saber"},
                {"support": 1003},
            ):
                with self.subTest(k=k, constraints=constraints):
                    reference = experiment.exhaustive_topk(
                        self.atlas, self.roster, ENEMY, k, **constraints
                    )
                    pruned = experiment.pruned_topk(
                        self.atlas, self.roster, ENEMY, k, **constraints
                    )
                    self.assertEqual(pruned[0], reference[0])
                    self.assertEqual(pruned[1], reference[1])

    def test_party_order_is_canonical_ascending(self):
        top, _parked, _stats = experiment.pruned_topk(self.atlas, self.roster, ENEMY, 5)
        for row in top:
            self.assertEqual(row["svt_ids"], sorted(row["svt_ids"]))

    def test_no_ce_or_support_fields_are_emitted(self):
        top, _parked, _stats = experiment.pruned_topk(self.atlas, self.roster, ENEMY, 3)
        for row in top:
            self.assertEqual(set(row), {"svt_ids", "o1"})

    def test_support_is_fixed_and_never_a_party_member(self):
        top, _parked, _stats = experiment.pruned_topk(
            self.atlas, self.roster, ENEMY, 10, support=1003
        )
        self.assertTrue(top)
        for row in top:
            self.assertNotIn(1003, row["svt_ids"])

    def test_duplicate_identity_refused(self):
        duplicate = experiment.make_entry(1, 1000, "rider", "sky", ("arts",) * 5)
        with self.assertRaises(experiment.SearchInputError):
            experiment.make_roster([duplicate, duplicate])

    def test_max_cost_constraint_is_respected(self):
        top, _parked, _stats = experiment.pruned_topk(
            self.atlas, self.roster, ENEMY, 10, max_cost=5
        )
        self.assertTrue(top)
        by_id = {entry.svt_id: entry for entry in self.roster}
        for row in top:
            self.assertLessEqual(sum(by_id[i].cost for i in row["svt_ids"]), 5)

    def test_required_class_constraint_is_respected(self):
        top, _parked, _stats = experiment.pruned_topk(
            self.atlas, self.roster, ENEMY, 10, required_class="saber"
        )
        self.assertTrue(top)
        by_id = {entry.svt_id: entry for entry in self.roster}
        for row in top:
            self.assertTrue(any(by_id[i].class_name == "saber" for i in row["svt_ids"]))

    def test_no_valid_candidates_returns_empty(self):
        expected = experiment.exhaustive_topk(
            self.atlas, self.roster, ENEMY, 3, required_class="pretender"
        )
        self.assertEqual(expected, ([], []))
        top, parked, _stats = experiment.pruned_topk(
            self.atlas, self.roster, ENEMY, 3, required_class="pretender"
        )
        self.assertEqual((top, parked), ([], []))
        self.assertEqual(
            experiment.pruned_topk(self.atlas, self.roster, ENEMY, 0),
            (
                [],
                [],
                {"combinations": 0, "prefixes_visited": 0, "prefixes_pruned": 0, "prune_active": False},
            ),
        )

    def test_unknown_enemy_attribute_parks_every_party(self):
        unknown = EnemyScenario("SYN-UNKNOWN", "berserker", None, "synthetic")
        top, parked = experiment.exhaustive_topk(self.atlas, self.roster, unknown, 3)
        self.assertEqual(top, [])
        self.assertEqual(len(parked), 20)  # C(6, 3)
        top_pruned, parked_pruned, stats = experiment.pruned_topk(
            self.atlas, self.roster, unknown, 3
        )
        self.assertEqual((top_pruned, parked_pruned), (top, parked))
        self.assertFalse(stats["prune_active"])

    def test_unknown_identity_is_parked_not_guessed(self):
        roster = experiment.make_roster(
            _roster() + (experiment.make_entry(1099, 12000, "moonCancer", "sky", ("arts",) * 5),)
        )
        top, parked = experiment.exhaustive_topk(self.atlas, roster, ENEMY, 100)
        self.assertTrue(parked)
        for ids in parked:
            self.assertIn(1099, ids)
        for row in top:
            self.assertNotIn(1099, row["svt_ids"])
        top_pruned, parked_pruned, _stats = experiment.pruned_topk(
            self.atlas, roster, ENEMY, 100
        )
        self.assertEqual((top_pruned, parked_pruned), (top, parked))

    def test_identical_scores_tie_break_is_deterministic(self):
        roster = experiment.make_roster(
            [
                experiment.make_entry(i, 10000, "rider", "sky", ("arts", "arts", "buster", "quick", "quick"))
                for i in (2004, 2002, 2001, 2003)
            ]
        )
        reference = experiment.exhaustive_topk(self.atlas, roster, ENEMY, 2)
        pruned = experiment.pruned_topk(self.atlas, roster, ENEMY, 2)
        self.assertEqual(pruned[0], reference[0])
        self.assertEqual(
            [row["svt_ids"] for row in pruned[0]], [[2001, 2002, 2003], [2001, 2002, 2004]]
        )
        self.assertEqual(pruned[0], experiment.pruned_topk(self.atlas, roster, ENEMY, 2)[0])

    def test_prune_fires_and_remains_safe(self):
        roster = experiment.make_roster(
            [
                experiment.make_entry(1000, 100000, "rider", "sky", ("buster",) * 5),
                experiment.make_entry(2000, 1000, "archer", "human", ("arts",) * 5),
                experiment.make_entry(2001, 1100, "saber", "earth", ("arts",) * 5),
                experiment.make_entry(2002, 1200, "lancer", "sky", ("arts",) * 5),
                experiment.make_entry(2003, 1300, "caster", "star", ("arts",) * 5),
                experiment.make_entry(2004, 1400, "berserker", "human", ("arts",) * 5),
            ]
        )
        top, parked, stats = experiment.pruned_topk(self.atlas, roster, ENEMY, 1)
        top_reference, parked_reference = experiment.exhaustive_topk(
            self.atlas, roster, ENEMY, 1
        )
        self.assertEqual((top, parked), (top_reference, parked_reference))
        self.assertTrue(stats["prune_active"])
        self.assertGreater(stats["prefixes_pruned"], 0)


if __name__ == "__main__":
    unittest.main()
