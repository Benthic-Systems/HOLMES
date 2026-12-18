"""Damage-engine tests against the frozen damage model's published values."""

import os
import unittest

from holmes import damage
from holmes.atlas import AtlasSnapshot
from holmes.gate import GATE_CONSTANTS, _synthetic_party
from holmes.model import EnemyScenario, ServantSlot
from tests.synthetic_atlas import SyntheticAtlas
from tests import support

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.environ.get("HOLMES_CONFIG") or os.path.join(REPO_ROOT, "config", "example.json")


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


def _heterogeneous_party():
    """Three servants with different ATK, class, attribute and card spread."""
    return [
        ServantSlot(
            "SYN-RIDER", 9001, 15000, 0, "rider", "sky",
            ("arts", "buster", "quick", "arts", "buster"),
        ),
        ServantSlot(
            "SYN-ARCHER", 9002, 9000, 0, "archer", "human",
            ("buster", "buster", "arts", "quick", "quick"),
        ),
        ServantSlot(
            "SYN-BERSERKER", 9003, 12000, 0, "berserker", "star",
            ("arts", "quick", "buster", "arts", "quick"),
        ),
    ]


def _party_with_card_types(cards):
    """Split 15 card types across three synthetic servants."""
    if len(cards) != 15:
        raise ValueError("expected 15 cards")
    return [
        ServantSlot(
            "SYN-%d" % index, 9100 + index, 12000, 0, "rider", "sky",
            tuple(cards[index * 5:(index + 1) * 5]),
        )
        for index in range(3)
    ]


def _ordered_draws(deck):
    """Every ordered 3-card draw without replacement (15 * 14 * 13)."""
    for first in range(len(deck)):
        for second in range(len(deck)):
            if second == first:
                continue
            for third in range(len(deck)):
                if third in (first, second):
                    continue
                yield first, second, third


def _enumerated_main_term(atlas, party, enemy, random_mod, attribute_override=None):
    """Brute-force O1 main term over ordered draws (independent of the marginal form)."""
    deck = damage.deck_cards(party)
    total = 0.0
    draws = 0
    for first, second, third in _ordered_draws(deck):
        draws += 1
        for position, index in ((1, first), (2, second), (3, third)):
            servant, card_type = deck[index]
            if enemy.attribute is None:
                attribute = attribute_override
            else:
                attribute = atlas.attribute_relation(servant.attribute, enemy.attribute) / 1000.0
            entry = atlas.card(card_type, position)
            total += (
                servant.atk_displayed
                * ((entry.get("addAtk", 0) + entry.get("adjustAtk", 0)) / 1000.0)
                * (atlas.class_attack_rate(servant.class_name) / 1000.0)
                * (atlas.class_relation(servant.class_name, enemy.enemy_class) / 1000.0)
                * attribute
                * random_mod
                * 0.23
            )
    if draws != 15 * 14 * 13:
        raise AssertionError("expected 2730 ordered draws, got %d" % draws)
    return total / draws


def _enumerated_chain_term(atlas, party):
    """Exact expected Buster-chain term over ordered draws."""
    deck = damage.deck_cards(party)
    rate = atlas.constant("CHAINBONUS_BUSTER_RATE") / 1000.0
    total = 0.0
    draws = 0
    for first, second, third in _ordered_draws(deck):
        draws += 1
        drawn = (deck[first], deck[second], deck[third])
        if all(card_type == "buster" for _servant, card_type in drawn):
            total += rate * sum(servant.atk_displayed for servant, _card in drawn)
    return total / draws


def _enumerated_chain_probability(party):
    deck = damage.deck_cards(party)
    hits = 0
    draws = 0
    for first, second, third in _ordered_draws(deck):
        draws += 1
        if all(deck[index][1] == "buster" for index in (first, second, third)):
            hits += 1
    return hits / draws


@support.requires_frozen_data(_data_available(), "frozen Atlas snapshot not available on this host")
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

    def test_main_term_is_the_exact_marginal_expectation(self):
        # Independently rebuild the (1/15) * sum over 15 cards * 3 positions
        # aggregation from the same frozen primitives and compare exactly.
        party = _synthetic_party("rider", 12000)
        enemy = EnemyScenario("T", "saber", "human", "test")
        expected = 0.0
        for servant, card_type in damage.deck_cards(party):
            tri = self.atlas.class_relation(servant.class_name, enemy.enemy_class) / 1000.0
            cls = self.atlas.class_attack_rate(servant.class_name) / 1000.0
            attr = self.atlas.attribute_relation(servant.attribute, enemy.attribute) / 1000.0
            for position in (1, 2, 3):
                entry = self.atlas.card(card_type, position)
                factor = (entry.get("addAtk", 0) + entry.get("adjustAtk", 0)) / 1000.0
                expected += servant.atk_displayed * factor * cls * tri * attr * 1.0 * 0.23
        expected /= 15.0
        self.assertAlmostEqual(
            damage.main_term(self.atlas, party, enemy, random_mod=1.0), expected, places=9
        )

    def test_main_and_chain_scale_linearly_with_atk(self):
        enemy = EnemyScenario("T", "saber", "human", "test")
        low = _synthetic_party("rider", 12000)
        high = _synthetic_party("rider", 24000)
        self.assertAlmostEqual(
            damage.main_term(self.atlas, high, enemy, 1.0)
            / damage.main_term(self.atlas, low, enemy, 1.0),
            2.0,
            places=9,
        )
        self.assertAlmostEqual(
            damage.chain_term(self.atlas, high) / damage.chain_term(self.atlas, low),
            2.0,
            places=9,
        )

    def test_main_term_requires_fifteen_cards(self):
        party = _synthetic_party("rider", 12000)[:2]  # 10 cards
        with self.assertRaises(ValueError):
            damage.main_term(self.atlas, party, self.enemy, 1.0, 1.0)

    def test_unknown_attribute_requires_a_declared_band(self):
        party = _synthetic_party("rider", 12000)
        enemy = EnemyScenario("U", "saber", None, "test")
        with self.assertRaises(ValueError):
            damage.main_term(self.atlas, party, enemy, 1.0)

    def test_attribute_override_is_ignored_for_a_known_attribute(self):
        party = _synthetic_party("rider", 12000)
        enemy = EnemyScenario("K", "saber", "human", "test")
        self.assertEqual(
            damage.main_term(self.atlas, party, enemy, 1.0, 0.9),
            damage.main_term(self.atlas, party, enemy, 1.0),
        )

    def test_chain_term_uses_mean_atk_of_buster_cards_only(self):
        # Only the first servant has Buster cards; the mean must be over the
        # Buster cards (10,000), not over servants (20,000) or all cards.
        party = [
            ServantSlot("BUSTER", 1, 10000, 0, "rider", "star", ("buster",) * 5),
            ServantSlot("ARTS", 2, 20000, 0, "rider", "star", ("arts",) * 5),
            ServantSlot("QUICK", 3, 30000, 0, "rider", "star", ("quick",) * 5),
        ]
        rate = self.atlas.constant("CHAINBONUS_BUSTER_RATE") / 1000.0
        expected = rate * 3.0 * 10000 * (5.0 / 15.0) ** 3
        self.assertAlmostEqual(damage.chain_term(self.atlas, party), expected, places=9)

    def test_turn_damage_emits_attribute_band_only_when_unknown(self):
        party = _synthetic_party("rider", 12000)
        known = damage.turn_damage(self.atlas, party, EnemyScenario("K", "saber", "human", "t"))
        unknown = damage.turn_damage(self.atlas, party, EnemyScenario("U", "saber", None, "t"))
        # Known attribute: no band applies (the field is [None] by construction).
        self.assertEqual(known["attribute_band"], [None])
        self.assertEqual(unknown["attribute_band"], [0.9, 1.0, 1.1])
        self.assertEqual(unknown["random_band"], [0.9, 1.0, 1.1])

    def test_turn_damage_is_rounding_of_the_declared_terms(self):
        party = _synthetic_party("rider", 12000)
        enemy = EnemyScenario("K", "saber", "human", "t")
        result = damage.turn_damage(self.atlas, party, enemy)
        chain = damage.chain_term(self.atlas, party)
        self.assertEqual(result["mean"], round(damage.main_term(self.atlas, party, enemy, 1.0) + chain, 3))
        self.assertEqual(result["min"], round(damage.main_term(self.atlas, party, enemy, 0.9) + chain, 3))
        self.assertEqual(result["max"], round(damage.main_term(self.atlas, party, enemy, 1.1) + chain, 3))

    def test_chain_term_is_zero_without_buster_cards(self):
        party = [
            ServantSlot(
                label="NO-BUSTER-%d" % index,
                svt_id=0,
                atk_displayed=12000,
                hp_displayed=0,
                class_name="rider",
                attribute="star",
                cards=("arts", "arts", "arts", "quick", "quick"),
            )
            for index in range(3)
        ]
        self.assertEqual(damage.chain_term(self.atlas, party), 0.0)

    def test_chain_term_is_the_declared_independent_position_approximation(self):
        # SC-3: chain = rate * 3 * meanBusterATK * (B/15)^3, NOT the exact
        # hypergeometric probability of drawing three Buster cards.
        party = _synthetic_party("rider", 12000)
        buster_atks = [s.atk_displayed for s in party for t in s.cards if t == "buster"]
        buster_count = len(buster_atks)
        mean_buster_atk = sum(buster_atks) / buster_count
        rate = self.atlas.constant("CHAINBONUS_BUSTER_RATE") / 1000.0
        expected = rate * 3.0 * mean_buster_atk * (buster_count / 15.0) ** 3
        self.assertAlmostEqual(damage.chain_term(self.atlas, party), expected, places=9)

    def test_chain_approximation_overestimates_the_exact_shuffle_expectation(self):
        # SC-3, encoded: for a thirds deck the approximation (B/15)^3 is
        # larger than the exact without-replacement probability.
        buster_count = 5
        approximation = (buster_count / 15.0) ** 3
        exact = buster_count * (buster_count - 1) * (buster_count - 2) / (15 * 14 * 13)
        self.assertAlmostEqual(exact, 60.0 / 2730.0, places=12)
        self.assertGreater(approximation, exact)

    def test_turn_damage_does_not_mutate_the_party(self):
        party = _synthetic_party("rider", 12000)
        before = [(s.label, s.svt_id, s.atk_displayed, s.cards) for s in party]
        damage.turn_damage(self.atlas, party, EnemyScenario("K", "saber", "human", "t"))
        after = [(s.label, s.svt_id, s.atk_displayed, s.cards) for s in party]
        self.assertEqual(before, after)


class _OrderedDrawOracleCases:
    """Shared ordered-draw oracle cases; subclasses supply ``atlas``.

    Not a TestCase itself, so it is never collected on its own.
    """

    atlas = None

    def test_main_term_matches_ordered_draw_enumeration(self):
        party = _heterogeneous_party()
        cases = (
            (EnemyScenario("K-SABER", "saber", "human", "test"), 1.0, None),
            (EnemyScenario("K-CASTER", "caster", "earth", "test"), 0.9, None),
            (EnemyScenario("U-BERSERKER", "berserker", None, "test"), 1.0, 1.0),
            (EnemyScenario("U-BERSERKER-LOW", "berserker", None, "test"), 0.9, 0.9),
            (EnemyScenario("U-BERSERKER-MIX", "berserker", None, "test"), 0.9, 1.1),
        )
        for enemy, random_mod, override in cases:
            with self.subTest(enemy=enemy.scenario_id, random=random_mod, attribute=override):
                # places=6: the two summation orders differ at ~1e-10 absolute
                # (float accumulation), far below any modelled precision.
                self.assertAlmostEqual(
                    damage.main_term(self.atlas, party, enemy, random_mod, override),
                    _enumerated_main_term(self.atlas, party, enemy, random_mod, override),
                    places=6,
                )

    def test_chain_term_quantified_against_ordered_draw_enumeration(self):
        party = _heterogeneous_party()
        buster_atks = [s.atk_displayed for s in party for t in s.cards if t == "buster"]
        count = len(buster_atks)
        mean = sum(buster_atks) / count
        rate = self.atlas.constant("CHAINBONUS_BUSTER_RATE") / 1000.0
        exact = _enumerated_chain_term(self.atlas, party)
        hypergeometric = rate * 3.0 * mean * count * (count - 1) * (count - 2) / (15 * 14 * 13)
        self.assertAlmostEqual(exact, hypergeometric, places=9)
        self.assertAlmostEqual(
            damage.chain_term(self.atlas, party),
            rate * 3.0 * mean * (count / 15.0) ** 3,
            places=9,
        )
        # SC-3: the frozen independent-position approximation is NOT the exact
        # without-replacement expectation; it overestimates here.
        self.assertGreater(damage.chain_term(self.atlas, party), exact)

    def test_chain_probability_for_every_buster_count(self):
        for count in range(16):
            party = _party_with_card_types(["buster"] * count + ["arts"] * (15 - count))
            enumerated = _enumerated_chain_probability(party)
            exact = count * (count - 1) * (count - 2) / (15 * 14 * 13)
            approximation = (count / 15.0) ** 3
            self.assertAlmostEqual(enumerated, exact, places=12, msg="B=%d" % count)
            if 0 < count < 15:
                self.assertGreater(approximation, exact, "B=%d" % count)
            else:
                self.assertAlmostEqual(approximation, exact, places=12, msg="B=%d" % count)


@support.requires_frozen_data(_data_available(), "frozen Atlas snapshot not available on this host")
class TestOrderedDrawOracle(_OrderedDrawOracleCases, unittest.TestCase):
    """Oracle against the FROZEN Atlas snapshot (the V4/V5 evidence line)."""

    @classmethod
    def setUpClass(cls):
        cls.atlas = _load_atlas()


class TestOrderedDrawOracleSynthetic(_OrderedDrawOracleCases, unittest.TestCase):
    """The same oracle against the EXPLICITLY SYNTHETIC Atlas test double.

    Runs on any host: no frozen snapshot is read. This is NOT V4 evidence and
    its values are never compared with the frozen snapshot.
    """

    atlas = SyntheticAtlas()


if __name__ == "__main__":
    unittest.main()
