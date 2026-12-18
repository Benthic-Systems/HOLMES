"""EXPLICITLY SYNTHETIC Atlas test double - NOT the frozen Atlas snapshot.

This module exists so oracle tests can run on any host without the external
frozen Atlas snapshot. Every value here is INVENTED to be heterogeneous across
card types, positions, classes and attributes; none is fetched, and none may be
compared with the frozen V4/V5 evidence or used as a real game-data source.

It implements only the accessor surface the O1 arithmetic uses
(``card``, ``class_attack_rate``, ``class_relation``, ``attribute_relation``,
``constant``). It is a test double, not a production data source: the real
``holmes.atlas.AtlasSnapshot`` remains the only frozen-data accessor.
"""


class SyntheticAtlas:
    """Heterogeneous, explicitly synthetic stand-in for AtlasSnapshot."""

    CARD = {
        "arts": {
            1: {"adjustAtk": 1000, "addAtk": 0},
            2: {"adjustAtk": 1200, "addAtk": 0},
            3: {"adjustAtk": 1400, "addAtk": 0},
        },
        "buster": {
            1: {"adjustAtk": 1500, "addAtk": 500},
            2: {"adjustAtk": 1800, "addAtk": 0},
            3: {"adjustAtk": 2100, "addAtk": 0},
        },
        "quick": {
            1: {"adjustAtk": 800, "addAtk": 0},
            2: {"adjustAtk": 960, "addAtk": 0},
            3: {"adjustAtk": 1120, "addAtk": 0},
        },
    }

    CLASS_ATTACK_RATE = {
        "saber": 1000,
        "archer": 950,
        "lancer": 1050,
        "rider": 1000,
        "caster": 900,
        "berserker": 1100,
    }

    # Invented asymmetric matrix (attacker -> defender), NOT NiceClassRelation.
    CLASS_RELATION = {
        "saber": {"saber": 1000, "archer": 500, "lancer": 2000, "rider": 1000, "caster": 900, "berserker": 2000},
        "archer": {"saber": 2000, "archer": 1000, "lancer": 500, "rider": 1000, "caster": 1000, "berserker": 2000},
        "lancer": {"saber": 500, "archer": 2000, "lancer": 1000, "rider": 1000, "caster": 1000, "berserker": 2000},
        "rider": {"saber": 1000, "archer": 1000, "lancer": 1000, "rider": 1000, "caster": 2000, "berserker": 2000},
        "caster": {"saber": 1100, "archer": 900, "lancer": 1000, "rider": 500, "caster": 1000, "berserker": 2000},
        "berserker": {"saber": 1500, "archer": 1500, "lancer": 1500, "rider": 1500, "caster": 1500, "berserker": 1000},
    }

    # Invented cycle, NOT NiceAttributeRelation.
    ATTRIBUTE_RELATION = {
        "human": {"human": 1000, "sky": 1100, "earth": 900, "star": 1000, "beast": 1000},
        "sky": {"human": 900, "sky": 1000, "earth": 1100, "star": 1000, "beast": 1000},
        "earth": {"human": 1100, "sky": 900, "earth": 1000, "star": 1000, "beast": 1000},
        "star": {"human": 1000, "sky": 1000, "earth": 1000, "star": 1000, "beast": 1100},
        "beast": {"human": 1000, "sky": 1000, "earth": 1000, "star": 1100, "beast": 1000},
    }

    CONSTANTS = {"ATTACK_RATE": 230, "CHAINBONUS_BUSTER_RATE": 200}

    def card(self, card_type, position):
        return self.CARD[card_type][position]

    def class_attack_rate(self, class_name):
        return self.CLASS_ATTACK_RATE[class_name]

    def class_relation(self, attacker, defender):
        return self.CLASS_RELATION[attacker][defender]

    def attribute_relation(self, attacker, defender):
        return self.ATTRIBUTE_RELATION[attacker][defender]

    def constant(self, name):
        return self.CONSTANTS[name]
