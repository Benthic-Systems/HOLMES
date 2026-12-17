"""Damage-engine tests against the frozen damage model's published values."""

import os
import unittest

from holmes import damage
from holmes.atlas import AtlasSnapshot
from holmes.gate import GATE_CONSTANTS, _synthetic_party
from holmes.model import EnemyScenario

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(REPO_ROOT, "config", "example.json")


def _load_atlas():
    from holmes.cli import _build_atlas
    from holmes.config import load_config

    return _build_atlas(load_config(CONFIG_PATH))


def _data_available():
    if not os.path.exists(CONFIG_PATH):
        return False
    from holmes.config import load_config, validate_config

    try:
        return not validate_config(load_config(CONFIG_PATH))
    except Exception:
        return False


@unittest.skipUnless(_data_available(), "frozen Atlas snapshot not available on this host")
class TestDamageModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = _load_atlas()
        cls.enemy = EnemyScenario("T", "saber", None, "test")

    def test_published_turn_values_reproduce_exactly(self):
        # Frozen damage model section 5: ATK 12,000, thirds deck, vs Saber,
        # mean random, neutral attribute.
        expected = {"rider": 11656, "archer": 21907, "lancer": 6246, "berserker": 19060}
        for class_name, published in expected.items():
            party = _synthetic_party(class_name, GATE_CONSTANTS["v4"]["atk"])
            main = damage.main_term(self.atlas, party, self.enemy, 1.0, 1.0)
            chain = damage.chain_term(self.atlas, party)
            self.assertEqual(round(main + chain), published, class_name)

    def test_thirds_deck_chain_term_matches_frozen_arithmetic(self):
        party = _synthetic_party("rider", 12000)
        # Frozen model: ATK x 0.6 / 27 = ATK x 0.02222.
        self.assertAlmostEqual(damage.chain_term(self.atlas, party), 12000 * 0.6 / 27.0, places=9)

    def test_random_and_attribute_bands(self):
        party = _synthetic_party("rider", 12000)
        known = damage.turn_damage(self.atlas, party, EnemyScenario("K", "saber", "human", "t"))
        unknown = damage.turn_damage(self.atlas, party, EnemyScenario("U", "saber", None, "t"))
        self.assertLess(known["min"], known["mean"])
        self.assertLess(known["mean"], known["max"])
        self.assertLess(unknown["min"], known["min"])
        self.assertGreater(unknown["max"], known["max"])
        self.assertEqual(unknown["attribute_band"], [0.9, 1.0, 1.1])

    def test_band_ordering_for_example_roster(self):
        from holmes.roster import load_roster, party_by_labels
        from holmes.config import load_config

        config = load_config(CONFIG_PATH)
        roster = load_roster(config["roster_path"], self.atlas)
        party = party_by_labels(roster, ["Nemo", "Nemo Santa", "Nemo Noah"])
        for enemy_class, attribute in (("lancer", "human"), ("berserker", "human"), ("berserker", None)):
            result = damage.turn_damage(
                self.atlas, party, EnemyScenario("S", enemy_class, attribute, "t")
            )
            self.assertLessEqual(result["min"], result["mean"])
            self.assertLessEqual(result["mean"], result["max"])

    def test_first_card_sensitivity_is_labelled_and_positive(self):
        party = _synthetic_party("rider", 12000)
        delta = damage.first_card_bonus_sensitivity(self.atlas, party, self.enemy)
        self.assertGreater(delta, 0.0)


if __name__ == "__main__":
    unittest.main()
