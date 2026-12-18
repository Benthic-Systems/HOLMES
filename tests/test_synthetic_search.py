"""Tests for the ISOLATED NON-PRODUCTION synthetic search experiment.

Nothing here activates Phase 2: no real export, no SAINTGRAPH data, no CE
inventory, no device. The production search/ranking/gate code is not used for
the experiment's control flow (only the O1 arithmetic is used read-only for
scoring).
"""

import random
import unittest
from itertools import combinations
from unittest import mock

from holmes import damage
from holmes.model import EnemyScenario
from tests import synthetic_search as experiment
from tests.synthetic_atlas import SyntheticAtlas

ENEMY = EnemyScenario("SYN-BERSERKER", "berserker", "human", "synthetic")

# Explicit deterministic fixture for the reported prune-miss case (no random
# dependency): enemy saber/human, K=3. The old 0.12*max-ATK bound dropped the
# true third [4, 6, 7] (27164.260888) in favour of [1, 2, 7] (27095.2889547).
REPORTED_ENEMY = EnemyScenario("REPORTED", "saber", "human", "reported synthetic case")
REPORTED_CASE_ROWS = (
    (1, 15609, "rider", "beast", ["arts", "buster", "quick", "arts", "arts"]),
    (2, 21328, "archer", "beast", ["quick", "quick", "buster", "arts", "quick"]),
    (3, 6285, "berserker", "human", ["quick", "arts", "arts", "arts", "buster"]),
    (4, 10382, "rider", "star", ["buster", "buster", "buster", "arts", "buster"]),
    (5, 8054, "archer", "star", ["quick", "buster", "arts", "arts", "quick"]),
    (6, 17606, "rider", "earth", ["buster", "buster", "quick", "buster", "buster"]),
    (7, 15673, "berserker", "star", ["buster", "buster", "quick", "buster", "buster"]),
    (8, 10813, "saber", "star", ["quick", "arts", "quick", "buster", "quick"]),
)


def _reported_roster():
    return experiment.make_roster(
        [
            experiment.make_entry(svt_id, atk, class_name, attribute, cards)
            for svt_id, atk, class_name, attribute, cards in REPORTED_CASE_ROWS
        ]
    )

CLASSES = ["saber", "archer", "lancer", "rider", "caster", "berserker"]
ATTRIBUTES = ["human", "sky", "earth", "star", "beast"]
CARD_TYPES = ["buster", "arts", "quick"]


class _VaryingRateAtlas(SyntheticAtlas):
    """Synthetic double with an overridable Buster-chain rate."""

    def __init__(self, rate):
        self.rate = rate

    def constant(self, name):
        if name == "CHAINBONUS_BUSTER_RATE":
            return self.rate
        return super().constant(name)


class _LowRateAtlas(SyntheticAtlas):
    """Reported rounding reproducer: tiny rates make raw scores nearly equal."""

    CONSTANTS = {"ATTACK_RATE": 1, "CHAINBONUS_BUSTER_RATE": 200}
    CLASS_ATTACK_RATE = {name: 1 for name in SyntheticAtlas.CLASS_ATTACK_RATE}


def _seeded_case(case_index, seed=4312):
    """Replay the documented seeded generator up to ``case_index`` (0-based).

    The rng call order that produced the originally reported case-52 numbers
    is not recorded, so this is a reconstruction of the documented recipe
    (8 entries; ATK 1000..29999, class/attribute/card choices from the listed
    sets), not a byte-for-byte replay of that report.
    """
    rng = random.Random(seed)
    roster = None
    for _ in range(case_index + 1):
        entries = []
        for index in range(8):
            atk = rng.randrange(1000, 30000)
            class_name = rng.choice(CLASSES)
            attribute = rng.choice(ATTRIBUTES)
            cards = [rng.choice(CARD_TYPES) for _ in range(5)]
            entries.append(experiment.make_entry(index + 1, atk, class_name, attribute, cards))
        roster = experiment.make_roster(entries)
    return roster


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

    def test_entrypoints_canonicalize_roster_order(self):
        # Reported case: five identical entries, K=2. Any caller order must
        # yield the same ascending-ID canonical tuples.
        roster = experiment.make_roster(
            [experiment.make_entry(i, 10000, "saber", "human", ("arts",) * 5) for i in range(1, 6)]
        )
        enemy = EnemyScenario("CANON", "saber", "human", "synthetic")
        expected = [[1, 2, 3], [1, 2, 4]]
        variants = (
            roster,
            roster[::-1],
            tuple(roster[index] for index in (2, 0, 4, 1, 3)),
        )
        for variant in variants:
            for function in (experiment.exhaustive_topk, experiment.pruned_topk):
                result = function(self.atlas, variant, enemy, 2)[0]
                self.assertEqual([row["svt_ids"] for row in result], expected)

    def test_entrypoints_canonicalize_parked_outputs(self):
        roster = experiment.make_roster(
            [
                experiment.make_entry(1, 1000, "rider", "sky", ("arts",) * 5),
                experiment.make_entry(2, 1000, "archer", "human", ("arts",) * 5),
                experiment.make_entry(3, 1000, "moonCancer", "sky", ("arts",) * 5),
            ]
        )
        enemy = EnemyScenario("CANON", "saber", "human", "synthetic")
        for variant in (roster, roster[::-1]):
            top, parked = experiment.exhaustive_topk(self.atlas, variant, enemy, 5)
            self.assertEqual(top, [])
            self.assertEqual(parked, [(1, 2, 3)])
            top_pruned, parked_pruned, _stats = experiment.pruned_topk(
                self.atlas, variant, enemy, 5
            )
            self.assertEqual((top_pruned, parked_pruned), (top, parked))

    def test_no_ce_or_support_fields_are_emitted(self):
        top, _parked, _stats = experiment.pruned_topk(self.atlas, self.roster, ENEMY, 3)
        for row in top:
            self.assertEqual(
                set(row), {"svt_ids", "o1", "enemy_attribute", "attribute_band"}
            )
            self.assertFalse(any("ce" in key or "support" in key for key in row))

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

    def test_malformed_atk_rejected(self):
        # None/bool/negative/NaN/inf must be rejected, never scored.
        for atk in (None, True, False, -1, float("nan"), float("inf"), 1.5):
            with self.subTest(atk=atk):
                with self.assertRaises(experiment.SearchInputError):
                    experiment.make_roster(
                        [experiment.make_entry(1, atk, "rider", "sky", ("arts",) * 5)]
                    )

    def test_search_functions_revalidate_bypassed_entries(self):
        # Even if a caller bypasses make_roster, the search never scores
        # malformed entries.
        bad = (experiment.make_entry(1, None, "rider", "sky", ("arts",) * 5),)
        for function in (experiment.exhaustive_topk, experiment.pruned_topk):
            with self.subTest(function=function.__name__):
                with self.assertRaises(experiment.SearchInputError):
                    function(self.atlas, bad, ENEMY, 1)

    def test_malformed_identity_and_cost_rejected(self):
        for svt_id in (None, True, 0, -1, 1.5):
            with self.subTest(svt_id=svt_id):
                with self.assertRaises(experiment.SearchInputError):
                    experiment.make_roster(
                        [experiment.make_entry(svt_id, 1000, "rider", "sky", ("arts",) * 5)]
                    )
        for cost in (None, True, -1, 1.5):
            with self.subTest(cost=cost):
                with self.assertRaises(experiment.SearchInputError):
                    experiment.make_roster(
                        [experiment.make_entry(1, 1000, "rider", "sky", ("arts",) * 5, cost=cost)]
                    )

    def test_malformed_class_attribute_and_cards_rejected(self):
        for overrides in (
            {"class_name": None},
            {"class_name": ""},
            {"attribute": None},
            {"attribute": 5},
            {"cards": ("arts",) * 4},
            {"cards": ("arts", "arts", "arts", "arts", "shield")},
            {"cards": ("arts", "arts", "arts", "arts", 1)},
        ):
            fields = {
                "svt_id": 1,
                "atk": 1000,
                "class_name": "rider",
                "attribute": "sky",
                "cards": ("arts",) * 5,
            }
            fields.update(overrides)
            with self.subTest(**overrides):
                with self.assertRaises(experiment.SearchInputError):
                    experiment.make_roster([experiment.make_entry(**fields)])

    def test_invalid_constraints_rejected(self):
        for function in (experiment.exhaustive_topk, experiment.pruned_topk):
            for overrides in (
                {"k": -1},
                {"k": "3"},
                {"max_cost": -1},
                {"max_cost": True},
                {"required_class": ""},
                {"support": "1003"},
            ):
                arguments = {"k": 3}
                arguments.update(overrides)
                with self.subTest(function=function.__name__, **overrides):
                    with self.assertRaises(experiment.SearchInputError):
                        function(self.atlas, self.roster, ENEMY, **arguments)

    def test_non_finite_score_is_rejected_not_ranked(self):
        class _NanRateAtlas(SyntheticAtlas):
            def constant(self, name):
                if name == "ATTACK_RATE":
                    return float("nan")
                return super().constant(name)

        with self.assertRaises(experiment.SearchInputError):
            experiment.exhaustive_topk(_NanRateAtlas(), self.roster, ENEMY, 3)

    def test_negative_rate_disables_pruning_instead_of_mispruning(self):
        class _NegativeRateAtlas(SyntheticAtlas):
            def constant(self, name):
                if name == "ATTACK_RATE":
                    return -230
                return super().constant(name)

        atlas = _NegativeRateAtlas()
        top, _parked = experiment.exhaustive_topk(atlas, self.roster, ENEMY, 3)
        pruned, _p, stats = experiment.pruned_topk(atlas, self.roster, ENEMY, 3)
        self.assertFalse(stats["prune_active"])
        self.assertEqual(pruned, top)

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

    def test_unknown_enemy_attribute_uses_the_declared_band_midpoint(self):
        unknown = EnemyScenario("SYN-UNKNOWN", "berserker", None, "synthetic")
        top, parked = experiment.exhaustive_topk(self.atlas, self.roster, unknown, 3)
        self.assertTrue(top)
        # Nothing parks merely because the enemy attribute is UNKNOWN.
        self.assertEqual(parked, [])
        for row in top:
            self.assertEqual(row["enemy_attribute"], "UNKNOWN")
            self.assertEqual(row["attribute_band"], [0.9, 1.0, 1.1])
            party = tuple(entry for entry in self.roster if entry.svt_id in row["svt_ids"])
            self.assertEqual(row["o1"], damage.turn_damage(self.atlas, party, unknown)["mean"])
        top_pruned, parked_pruned, _stats = experiment.pruned_topk(
            self.atlas, self.roster, unknown, 3
        )
        self.assertEqual((top_pruned, parked_pruned), (top, parked))
        known = experiment.exhaustive_topk(self.atlas, self.roster, ENEMY, 1)[0]
        self.assertEqual(known[0]["enemy_attribute"], "human")
        self.assertIsNone(known[0]["attribute_band"])

    def test_pruned_matches_exhaustive_for_unknown_attribute(self):
        unknown = EnemyScenario("SYN-UNKNOWN", "berserker", None, "synthetic")
        for k in (1, 2, 3, 10):
            with self.subTest(k=k):
                reference = experiment.exhaustive_topk(self.atlas, self.roster, unknown, k)
                pruned = experiment.pruned_topk(self.atlas, self.roster, unknown, k)
                self.assertEqual(pruned[0], reference[0])
                self.assertEqual(pruned[1], reference[1])

    def test_unknown_identity_is_parked_not_guessed(self):
        roster = experiment.make_roster(
            _roster() + (experiment.make_entry(1099, 12000, "moonCancer", "sky", ("arts",) * 5),)
        )
        for enemy in (ENEMY, EnemyScenario("SYN-UNKNOWN", "berserker", None, "synthetic")):
            with self.subTest(attribute=enemy.attribute):
                top, parked = experiment.exhaustive_topk(self.atlas, roster, enemy, 100)
                self.assertTrue(parked)
                for ids in parked:
                    self.assertIn(1099, ids)
                for row in top:
                    self.assertNotIn(1099, row["svt_ids"])
                top_pruned, parked_pruned, _stats = experiment.pruned_topk(
                    self.atlas, roster, enemy, 100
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

    def test_chain_upper_bound_covers_an_all_buster_party(self):
        roster = experiment.make_roster(
            [
                experiment.make_entry(index, 30000, "rider", "sky", ("buster",) * 5)
                for index in (1, 2, 3)
            ]
        )
        chain = damage.chain_term(self.atlas, roster)
        bound = experiment.chain_upper_bound(self.atlas, roster)
        self.assertAlmostEqual(chain, 0.6 * 30000, places=9)
        self.assertGreaterEqual(bound, chain)
        # The old 0.12 * max-ATK assumption is NOT a bound for 15 Buster cards.
        self.assertGreater(chain, 0.12 * 30000)

    def test_chain_upper_bound_covers_every_party_on_seeded_rosters(self):
        for case_index in range(60):
            roster = _seeded_case(case_index)
            bound = experiment.chain_upper_bound(self.atlas, roster)
            for party in combinations(roster, 3):
                self.assertGreaterEqual(
                    bound, damage.chain_term(self.atlas, party), case_index
                )
            for k in (1, 2, 3):
                self.assertEqual(
                    experiment.pruned_topk(self.atlas, roster, ENEMY, k)[0],
                    experiment.exhaustive_topk(self.atlas, roster, ENEMY, k)[0],
                    (case_index, k),
                )

    def test_chain_upper_bound_scales_with_the_atlas_rate(self):
        roster = _roster()
        for rate in (0, 100, 200, 300, 500, 1000):
            atlas = _VaryingRateAtlas(rate)
            bound = experiment.chain_upper_bound(atlas, roster)
            for party in combinations(roster, 3):
                self.assertGreaterEqual(bound, damage.chain_term(atlas, party), rate)

    def test_seeded_regression_for_the_reported_defect_class(self):
        # With the old bound, this seeded case's K=3 pruned list omitted the
        # true third [2, 6, 8] (ids are 1-based). The exact reported case-52
        # numbers came from an rng call order that is not recorded, so they
        # are not reproduced here; this is the same defect class from the
        # same seed.
        roster = _seeded_case(125)
        top, _parked = experiment.exhaustive_topk(self.atlas, roster, ENEMY, 3)
        pruned, _p, _s = experiment.pruned_topk(self.atlas, roster, ENEMY, 3)
        self.assertEqual(pruned, top)
        self.assertIn([2, 6, 8], [row["svt_ids"] for row in pruned])

    def test_reported_prune_miss_case_is_fixed(self):
        roster = _reported_roster()
        top, _parked = experiment.exhaustive_topk(self.atlas, roster, REPORTED_ENEMY, 3)
        self.assertEqual(
            [row["svt_ids"] for row in top], [[2, 6, 7], [2, 4, 7], [4, 6, 7]]
        )
        self.assertAlmostEqual(top[2]["o1"], 27164.261, places=6)
        pruned, _p, _stats = experiment.pruned_topk(
            self.atlas, roster, REPORTED_ENEMY, 3
        )
        self.assertEqual(pruned, top)

    def test_reported_case_reproduces_the_old_failure_mode(self):
        roster = _reported_roster()
        top, _parked = experiment.exhaustive_topk(self.atlas, roster, REPORTED_ENEMY, 3)

        def old_bound(atlas, candidates):
            return 0.12 * max(entry.atk_displayed for entry in candidates)

        with mock.patch.object(experiment, "chain_upper_bound", old_bound), mock.patch.object(
            experiment, "_conservative", lambda value: value
        ):
            old_pruned, _p, _stats = experiment.pruned_topk(
                self.atlas, roster, REPORTED_ENEMY, 3
            )
        self.assertNotEqual(old_pruned, top)
        self.assertEqual(old_pruned[2]["svt_ids"], [1, 2, 7])
        self.assertAlmostEqual(old_pruned[2]["o1"], 27095.289, places=6)
        # Root cause: the old bound was below the actual chain term of the
        # true third party.
        winner = tuple(entry for entry in roster if entry.svt_id in (4, 6, 7))
        self.assertLess(old_bound(self.atlas, roster), damage.chain_term(self.atlas, winner))

    def test_scores_align_with_production_rounded_mean(self):
        for enemy in (ENEMY, EnemyScenario("SYN-UNKNOWN", "berserker", None, "synthetic")):
            for party in combinations(self.roster, 3):
                self.assertEqual(
                    experiment.party_score(self.atlas, party, enemy),
                    damage.turn_damage(self.atlas, party, enemy)["mean"],
                )

    def test_reported_rounding_tie_matches_production_ranking(self):
        atlas = _LowRateAtlas()
        enemy = EnemyScenario("ROUND", "saber", "human", "synthetic")
        roster = experiment.make_roster(
            [
                experiment.make_entry(index, atk, "saber", "human", ("arts",) * 5)
                for index, atk in enumerate((10000, 10000, 10000, 10001), start=1)
            ]
        )
        raw_scores = {
            tuple(entry.svt_id for entry in party): damage.main_term(atlas, party, enemy, 1.0)
            + damage.chain_term(atlas, party)
            for party in combinations(roster, 3)
        }
        # Raw scores differ, but the production 3-decimal mean ties them all.
        self.assertEqual(len({round(value, 3) for value in raw_scores.values()}), 1)
        self.assertGreater(len({round(value, 9) for value in raw_scores.values()}), 1)
        expected = [[1, 2, 3], [1, 2, 4]]
        self.assertEqual(
            [row["svt_ids"] for row in experiment.exhaustive_topk(atlas, roster, enemy, 2)[0]],
            expected,
        )
        self.assertEqual(
            [row["svt_ids"] for row in experiment.pruned_topk(atlas, roster, enemy, 2)[0]],
            expected,
        )
        # Same tie under an UNKNOWN enemy attribute: the ranked mean uses the
        # declared midpoint 1.0 (never an inferred attribute).
        unknown = EnemyScenario("ROUND-U", "saber", None, "synthetic")
        self.assertEqual(
            [row["svt_ids"] for row in experiment.pruned_topk(atlas, roster, unknown, 2)[0]],
            expected,
        )
        self.assertEqual(
            [row["svt_ids"] for row in experiment.exhaustive_topk(atlas, roster, unknown, 2)[0]],
            expected,
        )


if __name__ == "__main__":
    unittest.main()
