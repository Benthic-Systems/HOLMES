"""O1 objective tests: single objective, refusal of weights, determinism."""

import json
import os
import unittest

from holmes.config import load_config, validate_config
from holmes.objective import (
    DECISION_DATE,
    OBJECTIVE_ID,
    OBJECTIVE_NAME,
    TIE_BREAK_DIRECTION,
    TIE_BREAK_ID_SYSTEM,
    UnsupportedObjective,
    check_objective,
    rank,
    ranking_policy,
    score_composition,
)
from holmes.model import CompositionResult, EnemyScenario
from tests import support

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.environ.get("HOLMES_CONFIG") or os.path.join(REPO_ROOT, "config", "example.json")


def _composition_result(composition_id, svt_ids, mean, verdict="PASS"):
    """A minimal CompositionResult for pure ranking tests (no frozen data)."""
    return CompositionResult(
        composition_id=composition_id,
        labels=tuple(str(svt_id) for svt_id in svt_ids),
        svt_ids=tuple(svt_ids),
        scenario=EnemyScenario("S", "saber", "human", "test"),
        verdict=verdict,
        o1={"mean": mean} if mean is not None else None,
    )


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

    def test_weighted_sum_flag_refused(self):
        # The O1 decision adopts NO weighted sum; a true flag is refused, not ignored.
        with self.assertRaises(UnsupportedObjective):
            check_objective({"objective": "O1", "weighted_sum": True})
        self.assertEqual(check_objective({"objective": "O1", "weighted_sum": False}), "O1")

    def test_objective_metadata_is_the_decided_o1(self):
        # The objective decision is O1, single objective, no weighted sum.
        self.assertEqual(OBJECTIVE_ID, "O1")
        self.assertEqual(OBJECTIVE_NAME, "Expected damage per turn")
        self.assertEqual(DECISION_DATE, "2026-12-16")


class TestRanking(unittest.TestCase):
    """Spec 4.4 ranking, pure: O1 mean descending, then svtId ascending (SC-5)."""

    def test_tie_break_uses_svtid_ascending(self):
        high_ids = _composition_result("HIGH-IDS", (405700, 405300, 403700), 100.0)
        low_ids = _composition_result("LOW-IDS", (403700, 405300, 405700), 100.0)
        ranked = rank([high_ids, low_ids])
        self.assertEqual([r.composition_id for r in ranked], ["LOW-IDS", "HIGH-IDS"])

    def test_mean_descending_before_tie_break(self):
        lower = _composition_result("LOWER", (100,), 1.0)
        higher = _composition_result("HIGHER", (999,), 2.0)
        self.assertEqual([r.composition_id for r in rank([lower, higher])], ["HIGHER", "LOWER"])

    def test_unknown_ranks_after_pass(self):
        unknown = _composition_result("UNKNOWN", (1,), None, verdict="UNKNOWN")
        passed = _composition_result("PASS", (999,), 1.0)
        self.assertEqual([r.composition_id for r in rank([unknown, passed])], ["PASS", "UNKNOWN"])

    def test_ranking_is_deterministic(self):
        results = [
            _composition_result("A", (403700, 405300, 405700), 10.0),
            _composition_result("B", (105900, 405300, 403700), 10.0),
            _composition_result("C", (405700, 403700, 405300), 20.0),
            _composition_result("D", (1,), None, verdict="UNKNOWN"),
        ]
        first = [r.composition_id for r in rank(results)]
        second = [r.composition_id for r in rank(list(reversed(results)))]
        self.assertEqual(first, second)
        # C has the higher mean; A and B tie at 10.0 and are ordered by the
        # svtId tuple ascending (B starts with 105900 < A's 403700); D is UNKNOWN.
        self.assertEqual(first, ["C", "B", "A", "D"])

    def test_policy_reports_only_the_implemented_tie_break(self):
        policy = ranking_policy()
        self.assertEqual(
            policy["tie_break"],
            {"id_system": TIE_BREAK_ID_SYSTEM, "direction": TIE_BREAK_DIRECTION, "status": "IMPLEMENTED"},
        )
        self.assertEqual(policy["tie_break"]["id_system"], "svtId")
        self.assertEqual(policy["tie_break"]["direction"], "ascending")
        in_game = policy["in_game_list_order"]
        self.assertEqual(in_game["id_system"], "UNRESOLVED")
        self.assertEqual(in_game["direction"], "UNRESOLVED")
        self.assertIn("G-H", in_game["status"])
        # The in-game order is never equated with the implemented tie-break.
        self.assertNotEqual(in_game["id_system"], policy["tie_break"]["id_system"])
        self.assertTrue(policy["unknown_and_fail_rank_after_pass"])


@support.requires_frozen_data(_data_available(), "frozen Atlas snapshot not available on this host")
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
        self.assertIn("O1 computed", first["reason"])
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

    def test_per_servant_marks_unknown_attribute_as_band(self):
        party = self._party(["Nemo", "Nemo Santa", "Nemo Noah"])
        unknown = score_composition(
            "C@U", party, EnemyScenario("U", "berserker", None, "test"), self.atlas
        )
        for row in unknown.per_servant:
            self.assertEqual(row["attribute_vs_enemy"], "band")
            self.assertEqual(
                row["triangle_vs_enemy"],
                self.atlas.class_relation(row["class_name"], "berserker") / 1000.0,
            )
        known = score_composition(
            "C@K", party, EnemyScenario("K", "berserker", "human", "test"), self.atlas
        )
        for row in known.per_servant:
            self.assertIsInstance(row["attribute_vs_enemy"], float)
            self.assertEqual(
                row["attribute_vs_enemy"],
                self.atlas.attribute_relation(row["attribute"], "human") / 1000.0,
            )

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

    def test_run_output_reports_ranking_policy_and_tie_break_key(self):
        from holmes.cli import compute_run

        output = compute_run(self.config, self.atlas, self.roster)
        self.assertEqual(output["ranking_policy"], ranking_policy())
        for row in output["ranking"]:
            self.assertEqual(len(row["svt_ids"]), 3)
        means = [row["o1_mean"] for row in output["ranking"] if row["o1_mean"] is not None]
        self.assertEqual(means, sorted(means, reverse=True))

    def test_unknown_class_yields_unknown_verdict(self):
        party = self._party(["Nemo", "Nemo Santa", "Nemo Noah"])
        scenario = EnemyScenario("BAD", "notAClass", "human", "test")
        result = score_composition("C@S", party, scenario, self.atlas)
        self.assertEqual(result.verdict, "UNKNOWN")
        self.assertIsNone(result.o1)
        self.assertIn("required static field absent", result.reason)

    def test_duplicate_servant_in_party_refused(self):
        with self.assertRaises(ValueError):
            self._party(["Nemo", "Nemo", "Nemo"])


if __name__ == "__main__":
    unittest.main()
