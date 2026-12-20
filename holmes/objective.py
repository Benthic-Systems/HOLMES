"""Objective O1: expected damage per turn (user decision 2026-12-16).

The user selected O1 from the spec section 4.2 candidates by replying "o1".
Single objective only: NO weighted sum is adopted, and any config that
declares weights or another objective is refused rather than silently
reinterpreted.

O1(composition; enemy scenario) = expected damage of one 3-card turn under
the cards-only policy, from the frozen damage model's terms, with the
random modifier and (when the enemy attribute is UNKNOWN) the attribute
modifier emitted as bands. See holmes.damage for the exact arithmetic and
its declared assumptions.

Compositions are ranked by O1 mean descending, with the deterministic
tie-break of spec section 4.4 (Atlas svtId ascending). Every result carries
its verdict and the hard-limit declaration; a missing required static field
yields UNKNOWN, never a guessed number.
"""

from . import damage
from .atlas import MissingStaticField
from .errors import InputError
from .hardlimits import o1_hard_limit_block
from .model import CompositionResult

OBJECTIVE_ID = "O1"
OBJECTIVE_NAME = "Expected damage per turn"
DECISION_DATE = "2026-12-16"
DECISION_SOURCE = 'user reply "o1" to the objective candidates O1-O5'

# The tie-break HOLMES actually implements (spec 4.4 item 3). The in-game
# servant-list ID system and sort direction are NOT resolved (SAINTGRAPH G-H).
TIE_BREAK_ID_SYSTEM = "svtId"
TIE_BREAK_DIRECTION = "ascending"


def ranking_policy():
    """Declared ranking policy, including the IMPLEMENTED tie-break system.

    Only the HOLMES-side tie-break is reported as implemented: svtId
    ascending. The in-game list's ID system (collectionNo vs svtId) and sort
    direction remain UNRESOLVED (SAINTGRAPH G-H), and the two ID systems are
    never equated.
    """
    return {
        "primary": "O1 mean descending",
        "tie_break": {
            "id_system": TIE_BREAK_ID_SYSTEM,
            "direction": TIE_BREAK_DIRECTION,
            "status": "IMPLEMENTED",
        },
        "in_game_list_order": {
            "id_system": "UNRESOLVED",
            "direction": "UNRESOLVED",
            "status": "UNKNOWN (SAINTGRAPH G-H)",
            "note": "collectionNo vs svtId and the sort direction are unresolved; "
            "the two ID systems are never equated",
        },
        "unknown_and_fail_rank_after_pass": True,
    }


class UnsupportedObjective(InputError):
    """Only O1 is declared; no weighted sum has been adopted."""


def check_objective(config):
    """Refuse anything except the single objective O1."""
    objective = config.get("objective")
    if objective != OBJECTIVE_ID:
        raise UnsupportedObjective(
            "objective %r is not declared; only O1 is chosen (2026-12-16) and no "
            "weighted sum is adopted" % (objective,)
        )
    if config.get("weights"):
        raise UnsupportedObjective(
            "weights are declared but no weighted sum is adopted; O1 is a single objective"
        )
    if config.get("weighted_sum") not in (None, False):
        raise UnsupportedObjective(
            "weighted_sum is declared but no weighted sum is adopted; O1 is a single objective"
        )
    return OBJECTIVE_ID


def score_composition(composition_id, party, scenario, atlas):
    """O1 for one composition against one enemy scenario."""
    labels = tuple(servant.label for servant in party)
    svt_ids = tuple(servant.svt_id for servant in party)
    try:
        o1 = damage.turn_damage(atlas, party, scenario)
        per_servant = damage.per_servant_contributions(atlas, party, scenario)
        deck = [
            {"servant": servant.label, "card": card_type}
            for servant, card_type in damage.deck_cards(party)
        ]
    except MissingStaticField as exc:
        return CompositionResult(
            composition_id=composition_id,
            labels=labels,
            svt_ids=svt_ids,
            scenario=scenario,
            verdict="UNKNOWN",
            reason="required static field absent: %s" % exc,
            hard_limits=o1_hard_limit_block(),
        )
    return CompositionResult(
        composition_id=composition_id,
        labels=labels,
        svt_ids=svt_ids,
        scenario=scenario,
        verdict="PASS",
        reason="O1 computed on declared frozen inputs",
        o1=o1,
        per_servant=per_servant,
        deck=deck,
        hard_limits=o1_hard_limit_block(),
    )


def rank(results):
    """Deterministic ranking: O1 mean descending, then svtId tuple ascending.

    UNKNOWN/FAIL results rank after PASS results, preserving determinism.
    """
    def key(result):
        if result.verdict == "PASS" and result.o1 is not None:
            return (0, -result.o1["mean"], result.svt_ids)
        return (1, 0.0, result.svt_ids)

    return sorted(results, key=key)
