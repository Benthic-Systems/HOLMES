"""Tie-break ID-system assessment for the declared compositions (SC-5, G-H).

HOLMES ranks by svtId ascending (implemented and reported). The in-game ID
system (collectionNo vs svtId) and sort direction are UNRESOLVED (G-H). This
test compares HYPOTHETICAL keys {svtId, collectionNo} x {ascending, descending}
for the declared compositions, using only the verified svtId -> collectionNo
join present in the frozen Atlas snapshot.

It does NOT infer the in-game order, does NOT change ranking or gates, and
never equates the two ID systems. Skipped when the frozen snapshot is absent.
"""

import os
import unittest

from holmes.config import load_config, validate_config
from holmes.model import CompositionResult, EnemyScenario
from tests import support

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.environ.get("HOLMES_CONFIG") or os.path.join(REPO_ROOT, "config", "example.json")

ID_SYSTEMS = ("svtId", "collectionNo")
DIRECTIONS = ("ascending", "descending")


def _data_available():
    if not os.path.exists(CONFIG_PATH):
        return False
    try:
        return not validate_config(load_config(CONFIG_PATH))
    except Exception:
        return False


@support.requires_frozen_data(_data_available(), "frozen Atlas snapshot not available on this host")
class TestTieBreakIdSystems(unittest.TestCase):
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

    def _declared(self):
        return {
            "LOCKED-FRONT": self._party(["Nemo", "Nemo Santa", "Nemo Noah"]),
            "SWAP-TAKERU": self._party(["Nemo", "Nemo Santa", "Yamato Takeru"]),
        }

    @staticmethod
    def _key(party, id_system):
        return tuple(
            servant.svt_id if id_system == "svtId" else servant.collection_no
            for servant in party
        )

    def test_mapping_is_verified_and_ids_are_never_equated(self):
        for party in self._declared().values():
            for servant in party:
                self.assertIsInstance(servant.collection_no, int)
                self.assertNotEqual(servant.svt_id, servant.collection_no)

    def test_hypothetical_orders_for_declared_compositions(self):
        parties = self._declared()
        orders = {}
        for id_system in ID_SYSTEMS:
            for direction in DIRECTIONS:
                keys = {label: self._key(party, id_system) for label, party in parties.items()}
                orders[(id_system, direction)] = sorted(
                    keys, key=lambda label: keys[label], reverse=(direction == "descending")
                )
        # Exact orders under each HYPOTHETICAL key (never inferred as in-game):
        self.assertEqual(orders[("svtId", "ascending")], ["SWAP-TAKERU", "LOCKED-FRONT"])
        self.assertEqual(orders[("collectionNo", "ascending")], ["SWAP-TAKERU", "LOCKED-FRONT"])
        self.assertEqual(orders[("svtId", "descending")], ["LOCKED-FRONT", "SWAP-TAKERU"])
        self.assertEqual(orders[("collectionNo", "descending")], ["LOCKED-FRONT", "SWAP-TAKERU"])
        # For this declared pair the ID SYSTEM does not change the order;
        # only the DIRECTION does.
        self.assertEqual(orders[("svtId", "ascending")], orders[("collectionNo", "ascending")])
        self.assertEqual(orders[("svtId", "descending")], orders[("collectionNo", "descending")])

    def test_id_systems_can_order_servants_differently_in_general(self):
        # Illustration only: the two systems are genuinely different, so the
        # unresolved G-H question matters in general even though the declared
        # composition pair above does not distinguish them.
        by_svt = [s.label for s in sorted(self.roster, key=lambda s: s.svt_id)]
        by_collection = [s.label for s in sorted(self.roster, key=lambda s: s.collection_no)]
        self.assertNotEqual(by_svt, by_collection)

    def test_implemented_rank_reproduces_svtid_ascending_on_a_tie(self):
        from holmes.objective import rank

        parties = self._declared()
        scenario = EnemyScenario("TIE", "berserker", "human", "test")
        results = []
        for label, party in parties.items():
            results.append(
                CompositionResult(
                    composition_id=label,
                    labels=tuple(s.label for s in party),
                    svt_ids=tuple(s.svt_id for s in party),
                    scenario=scenario,
                    verdict="PASS",
                    o1={"mean": 1.0},  # forced tie: only the tie-break decides
                )
            )
        self.assertEqual(
            [r.composition_id for r in rank(results)], ["SWAP-TAKERU", "LOCKED-FRONT"]
        )

    def test_equal_means_in_the_declared_run_only_pair_identical_parties(self):
        from holmes.cli import compute_run

        output = compute_run(self.config, self.atlas, self.roster)
        rows = output["ranking"]
        tied_pairs = 0
        for index, first in enumerate(rows):
            for second in rows[index + 1:]:
                if first["o1_mean"] == second["o1_mean"] and first["o1_mean"] is not None:
                    tied_pairs += 1
                    # Same composition against different scenarios: the
                    # tie-break key is identical under either ID system.
                    self.assertEqual(first["svt_ids"], second["svt_ids"])
        self.assertGreater(tied_pairs, 0)


if __name__ == "__main__":
    unittest.main()
