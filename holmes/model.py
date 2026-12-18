"""Data model for the HOLMES offline planner.

Field status codes follow the team-comp spec section 2.1 envelope:

    R = readable from the in-game UI (account-specific; user-supplied here)
    D = derived by joining offline Atlas static data
    U = unfetched / blocked: stays null, never guessed

Hard limits L-1..L-8 (spec section 3.2) are never represented as values:
a field that a hard limit makes non-computable is U / None, and any probe
that would need an invented value returns UNKNOWN or FAIL (see
holmes.hardlimits).

Offline planner only: this module never spawns adb, never taps, never
reads the live game and never enters a measured window.
"""

from dataclasses import dataclass, field
from typing import Optional, Tuple

# Field status codes (spec section 2.1).
R = "R"  # readable from the in-game UI
D = "D"  # derived by joining offline Atlas static data
U = "U"  # unfetched / blocked: stays null, never guessed

# Card type names used by the planner, mapped to NiceCard keys by
# holmes.damage (facts.tsv CARD-TYPES: Arts=1, Buster=2, Quick=3).
CARD_TYPE_NAMES = ("arts", "buster", "quick")


@dataclass(frozen=True)
class FieldStatus:
    """Status and provenance of one field."""

    status: str  # R, D or U
    provenance: str

    def as_dict(self) -> dict:
        return {"status": self.status, "provenance": self.provenance}


@dataclass
class ServantSlot:
    """One servant in the example roster.

    Account-specific values (ATK/HP displayed) are user-supplied and
    marked R. Class, attribute and deck are joined from frozen Atlas
    NiceServant data and marked D. Everything a SAINTGRAPH gate or a hard
    limit blocks stays None with status U.
    """

    label: str
    svt_id: int
    atk_displayed: int  # R: in-game displayed ATK (Fou included)
    hp_displayed: int  # R: in-game displayed HP (Fou included)
    class_name: str  # D: NiceServant className
    attribute: str  # D: NiceServant attribute
    cards: Tuple[str, ...]  # D: NiceServant cards mapped to card type names
    collection_no: Optional[int] = None  # D
    provenance: dict = field(default_factory=dict)
    # U fields: blocked by SAINTGRAPH gates or hard limits. Always None.
    np_level: Optional[int] = None
    skill_levels: Optional[Tuple[int, ...]] = None
    fou_atk: Optional[int] = None
    fou_hp: Optional[int] = None
    ce_atk: Optional[int] = None
    bond: Optional[int] = None

    def field_status(self) -> dict:
        """Field status table with no silent defaults."""
        status = dict(self.provenance)
        status.setdefault("class_name", FieldStatus(D, "Atlas NiceServant className").as_dict())
        status.setdefault("attribute", FieldStatus(D, "Atlas NiceServant attribute").as_dict())
        status.setdefault("cards", FieldStatus(D, "Atlas NiceServant cards").as_dict())
        status.setdefault("atk_displayed", FieldStatus(R, "user in-game displayed ATK").as_dict())
        status.setdefault("hp_displayed", FieldStatus(R, "user in-game displayed HP").as_dict())
        for name in ("np_level", "skill_levels", "fou_atk", "fou_hp", "ce_atk", "bond"):
            status.setdefault(name, FieldStatus(U, "blocked at SAINTGRAPH gates or a hard limit").as_dict())
        return status

    def card_counts(self) -> dict:
        counts = {name: 0 for name in CARD_TYPE_NAMES}
        for card in self.cards:
            counts[card] += 1
        return counts


@dataclass(frozen=True)
class EnemyScenario:
    """One declared enemy scenario.

    ``attribute`` None means UNKNOWN, which is carried as the 0.9/1.0/1.1
    band (spec L-5), never as a guessed value.
    """

    scenario_id: str
    enemy_class: str
    attribute: Optional[str]
    source: str


@dataclass
class CompositionResult:
    """O1 result for one composition against one enemy scenario."""

    composition_id: str
    labels: Tuple[str, ...]
    svt_ids: Tuple[int, ...]
    scenario: EnemyScenario
    verdict: str  # PASS / UNKNOWN / FAIL
    reason: str = ""
    o1: Optional[dict] = None
    per_servant: Optional[list] = None
    deck: Optional[list] = None
    hard_limits: Optional[dict] = None

    def as_dict(self) -> dict:
        return {
            "composition_id": self.composition_id,
            "labels": list(self.labels),
            "svt_ids": list(self.svt_ids),
            "scenario": {
                "id": self.scenario.scenario_id,
                "enemy_class": self.scenario.enemy_class,
                "enemy_attribute": self.scenario.attribute,
                "enemy_attribute_status": "D" if self.scenario.attribute else "U",
                "source": self.scenario.source,
            },
            "objective": "O1",
            "verdict": self.verdict,
            "reason": self.reason,
            "o1": self.o1,
            "per_servant": self.per_servant,
            "deck": self.deck,
            "hard_limits": self.hard_limits,
        }
