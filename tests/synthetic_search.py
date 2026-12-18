"""ISOLATED NON-PRODUCTION synthetic general-roster search experiment.

NOT Phase 2 and NOT an activation of it: no real export, no SAINTGRAPH data,
no account data, no CE inventory, no device. It compares a safely pruned
top-K enumeration against an exhaustive reference on SMALL SYNTHETIC rosters,
scoring with the production O1 arithmetic (read-only) against the explicitly
synthetic Atlas test double (``tests.synthetic_atlas``).

Declared assumptions (none silent):

- A front-line party is an unordered SET of 3 DISTINCT synthetic servant
  identities; duplicate identities in a roster are refused.
- The party tuple is emitted in ascending svtId order. O1 as implemented is
  order-independent (the main term is additive per servant and the chain term
  depends only on Buster counts/ATK sum), so the canonical order exists only
  to make tie-break keys deterministic.
- The support identity is FIXED and external: it is never a front-line member
  and its effects are NOT modelled (support is never optimised in-window).
- No CE field is read, inferred or emitted anywhere; CE handling remains
  blocked.
- An UNKNOWN enemy attribute is SUPPORTED exactly like production O1: the
  ranked mean uses the declared band midpoint 1.0, and each row records the
  UNKNOWN label plus the 0.9/1.0/1.1 band; the actual attribute is never
  inferred. An identity the synthetic double cannot resolve PARKS the party
  (score None). It is never guessed.
- MALFORMED input is REJECTED (SearchInputError): non-strict-integer or
  non-positive IDs, non-strict-integer or negative ATK, bad cost, non-string
  class/attribute, invalid card lists, and invalid constraints (k, max_cost,
  required_class, support). A non-finite O1 score is also rejected, never
  ranked.
- top-K ranks SCORED parties by O1 descending, then by svtId tuple ascending;
  parked parties are reported separately, sorted by svtId tuple. Scores are
  rounded to 3 decimals exactly as production
  ``damage.turn_damage(...)["mean"]``, so ties match production ranking, and
  the prune bound carries a declared 0.0005 rounding allowance.
- The prune uses a STRICT upper-bound test (prune only when
  upper_bound < current K-th score), so a tied candidate with a smaller
  svtId tuple is never dropped.

The production ``holmes.search``, ``holmes.objective.rank``, the gate and all
frozen data are untouched.
"""

from dataclasses import dataclass
from itertools import combinations
import math

from holmes import damage


class SearchInputError(ValueError):
    """Malformed synthetic roster or constraint input."""


# Declared attribute band when the enemy attribute is UNKNOWN. The ranked mean
# uses the midpoint 1.0 EXACTLY as production turn_damage does; it is never an
# inference of the actual attribute.
ATTRIBUTE_BAND = (0.9, 1.0, 1.1)
ATTRIBUTE_BAND_MIDPOINT = 1.0


@dataclass(frozen=True)
class SyntheticEntry:
    """One synthetic roster identity (never a real FGO servant)."""

    label: str
    svt_id: int
    atk_displayed: int
    class_name: str
    attribute: str
    cards: tuple
    cost: int = 1


def make_entry(svt_id, atk, class_name, attribute, cards, cost=1, label=None):
    return SyntheticEntry(
        label=label or ("SYN-%r" % (svt_id,)),
        svt_id=svt_id,
        atk_displayed=atk,
        class_name=class_name,
        attribute=attribute,
        cards=tuple(cards),
        cost=cost,
    )


def _is_int(value):
    """Strict integer: JSON booleans are not counts or IDs."""
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_entries(entries):
    """Validate synthetic roster entries (fail-closed).

    Malformed values are REJECTED (SearchInputError): non-strict-integer or
    non-positive IDs, non-strict-integer/negative ATK (so None, bool, NaN,
    infinity and negatives cannot score), bad cost, non-string class or
    attribute, or a card list that is not five known card types.

    EXPLICITLY UNKNOWN data is a different contract: a well-formed but
    unknown class/attribute string is accepted and later PARKED by scoring
    (never guessed).
    """
    if not isinstance(entries, (list, tuple)):
        raise SearchInputError("roster must be a list of entries")
    for entry in entries:
        if not isinstance(entry, SyntheticEntry):
            raise SearchInputError("roster entries must be SyntheticEntry: %r" % (entry,))
        if not _is_int(entry.svt_id) or entry.svt_id <= 0:
            raise SearchInputError(
                "servant id must be a positive integer: %r" % (entry.svt_id,)
            )
        if not isinstance(entry.label, str) or not entry.label:
            raise SearchInputError("servant %d label must be a non-empty string" % entry.svt_id)
        if not _is_int(entry.atk_displayed) or entry.atk_displayed < 0:
            raise SearchInputError(
                "servant %d ATK must be an integer >= 0 (malformed is rejected, "
                "not treated as UNKNOWN): %r" % (entry.svt_id, entry.atk_displayed)
            )
        if not _is_int(entry.cost) or entry.cost < 0:
            raise SearchInputError(
                "servant %d cost must be an integer >= 0: %r" % (entry.svt_id, entry.cost)
            )
        if not isinstance(entry.class_name, str) or not entry.class_name:
            raise SearchInputError(
                "servant %d class must be a non-empty string (an unknown string parks)"
                % entry.svt_id
            )
        if not isinstance(entry.attribute, str) or not entry.attribute:
            raise SearchInputError(
                "servant %d attribute must be a non-empty string (an unknown string parks)"
                % entry.svt_id
            )
        if (
            not isinstance(entry.cards, tuple)
            or len(entry.cards) != 5
            or any(card not in ("arts", "buster", "quick") for card in entry.cards)
        ):
            raise SearchInputError(
                "servant %d must have exactly 5 cards among arts/buster/quick: %r"
                % (entry.svt_id, entry.cards)
            )
    ids = [entry.svt_id for entry in entries]
    if len(ids) != len(set(ids)):
        raise SearchInputError("duplicate servant identity in the synthetic roster")


def _canonical_roster(entries):
    """Validate entries and return them in the canonical ascending-svtId order."""
    _validate_entries(entries)
    return tuple(sorted(entries, key=lambda entry: entry.svt_id))


def make_roster(entries):
    """Validate and order a synthetic roster (fail-closed, ascending svtId)."""
    return _canonical_roster(entries)


def _check_constraints(k, max_cost, required_class, support):
    """Reject malformed search constraints instead of coercing them."""
    if not _is_int(k) or k < 0:
        raise SearchInputError("k must be an integer >= 0: %r" % (k,))
    if max_cost is not None and (not _is_int(max_cost) or max_cost < 0):
        raise SearchInputError("max_cost must be an integer >= 0 or None: %r" % (max_cost,))
    if required_class is not None and (
        not isinstance(required_class, str) or not required_class
    ):
        raise SearchInputError(
            "required_class must be a non-empty string or None: %r" % (required_class,)
        )
    if support is not None and not _is_int(support):
        raise SearchInputError("support must be an integer identity or None: %r" % (support,))


def servant_main(atlas, entry, enemy, random_mod=1.0, attribute_override=None):
    """Additive per-servant O1 main contribution (the prune bound basis).

    When the enemy attribute is UNKNOWN the caller must supply the declared
    band value (the ranked mean uses the midpoint 1.0); it is never inferred
    from the servant's own attribute.
    """
    if enemy.attribute is None:
        if attribute_override is None:
            raise ValueError("enemy attribute is UNKNOWN; a declared band value is required")
        attribute = attribute_override
    else:
        attribute = atlas.attribute_relation(entry.attribute, enemy.attribute) / 1000.0
    rate = atlas.constant("ATTACK_RATE") / 1000.0
    triangle = atlas.class_relation(entry.class_name, enemy.enemy_class) / 1000.0
    class_rate = atlas.class_attack_rate(entry.class_name) / 1000.0
    total = 0.0
    for card_type in entry.cards:
        for position in (1, 2, 3):
            card = atlas.card(card_type, position)
            total += (
                entry.atk_displayed
                * ((card.get("addAtk", 0) + card.get("adjustAtk", 0)) / 1000.0)
                * class_rate
                * triangle
                * attribute
                * random_mod
                * rate
            )
    return total / 15.0


def party_score(atlas, party, enemy):
    """O1 mean for a party, or None (UNKNOWN identity / parked) - never a guess.

    An UNKNOWN enemy attribute is NOT parked: production O1 supports it with a
    declared 0.9/1.0/1.1 band, and the ranked mean uses the midpoint 1.0. The
    actual attribute is never inferred. The score is ROUNDED to 3 decimals
    exactly like production ``damage.turn_damage(...)["mean"]``.

    A non-finite score is a data/atlas defect, not an UNKNOWN game field: it
    is REJECTED (SearchInputError), never ranked.
    """
    override = None if enemy.attribute is not None else ATTRIBUTE_BAND_MIDPOINT
    try:
        raw = (
            damage.main_term(atlas, party, enemy, 1.0, override)
            + damage.chain_term(atlas, party)
        )
    except (KeyError, ValueError):
        return None
    score = round(raw, 3)
    if not math.isfinite(score):
        raise SearchInputError(
            "non-finite O1 score for party %r; refusing to rank"
            % (tuple(entry.svt_id for entry in party),)
        )
    return score


def chain_upper_bound(atlas, roster):
    """Safe upper bound of the Buster-chain term for any 3-party of the roster.

    chain = rate * 3 * (S/B) * (B/15)^3 = rate * 3 * S * B^2 / 3375
    with S = Buster ATK sum and B = Buster card count of the party. A party has
    at most 15 cards, so B <= b_max and S <= the sum of the b_max largest
    Buster-card ATK values in the roster; the term is monotone increasing in
    both S and B (B >= 0). Hence

        chain <= rate * 3 * s_max * b_max^2 / 3375

    For the recorded rate 0.2 and b_max = 15 this is 0.04 * s_max, and at most
    0.6 * max ATK when all 15 cards are max-ATK Busters - NOT 0.12 * max ATK
    (which wrongly assumed S <= 3 * max ATK; a party has up to 15 cards).
    """
    rate = atlas.constant("CHAINBONUS_BUSTER_RATE") / 1000.0
    buster_atks = sorted(
        (entry.atk_displayed for entry in roster for card in entry.cards if card == "buster"),
        reverse=True,
    )
    if not buster_atks:
        return 0.0
    b_max = min(15, len(buster_atks))
    s_max = sum(buster_atks[:b_max])
    return rate * 3.0 * s_max * (b_max ** 2) / 3375.0


# Relative + absolute slack applied to the prune bound so float rounding in
# the bound (summed in a different order than damage.main_term) can never drop
# a true winner or tie. The prune test stays STRICT (<), so ties are kept.
ROUNDING_MARGIN = 1e-9

# Half of the 3-decimal quantum: the production O1 mean is rounded to 3
# decimals, so a rounded score can exceed the raw value by up to 0.0005. The
# bound adds this allowance before any prune comparison.
ROUNDING_ALLOWANCE = 0.0005


def _conservative(value):
    return value * (1.0 + ROUNDING_MARGIN) + ROUNDING_MARGIN


def _key(item):
    score, ids = item
    return (-score, ids)


def _insert(top, score, ids, k):
    item = (score, ids)
    if len(top) < k:
        top.append(item)
        top.sort(key=_key)
    elif _key(item) < _key(top[-1]):
        top.append(item)
        top.sort(key=_key)
        top.pop()


def _allowed(party, max_cost, required_class, support):
    if support is not None and any(entry.svt_id == support for entry in party):
        return False
    if max_cost is not None and sum(entry.cost for entry in party) > max_cost:
        return False
    if required_class is not None and not any(
        entry.class_name == required_class for entry in party
    ):
        return False
    return True


def _row(item, enemy):
    score, ids = item
    return {
        "svt_ids": list(ids),
        "o1": score,
        "enemy_attribute": enemy.attribute if enemy.attribute is not None else "UNKNOWN",
        "attribute_band": list(ATTRIBUTE_BAND) if enemy.attribute is None else None,
    }


def exhaustive_topk(atlas, roster, enemy, k, max_cost=None, required_class=None, support=None):
    """Reference: score every allowed combination, then rank and take top-K."""
    _check_constraints(k, max_cost, required_class, support)
    roster = _canonical_roster(roster)
    if k == 0:
        return [], []
    scored = []
    parked = []
    for party in combinations(roster, 3):
        if not _allowed(party, max_cost, required_class, support):
            continue
        ids = tuple(entry.svt_id for entry in party)
        score = party_score(atlas, party, enemy)
        if score is None:
            parked.append(ids)
        else:
            scored.append((score, ids))
    scored.sort(key=_key)
    return [_row(item, enemy) for item in scored[:k]], sorted(parked)


def pruned_topk(atlas, roster, enemy, k, max_cost=None, required_class=None, support=None):
    """Same result as exhaustive_topk, with a safe prefix upper-bound prune."""
    _check_constraints(k, max_cost, required_class, support)
    roster = _canonical_roster(roster)
    stats = {"combinations": 0, "prefixes_visited": 0, "prefixes_pruned": 0, "prune_active": False}
    if k == 0:
        return [], [], stats
    n = len(roster)
    mains = [0.0] * n
    chain_bound = 0.0
    prune_active = False
    override = None if enemy.attribute is not None else ATTRIBUTE_BAND_MIDPOINT
    try:
        mains = [
            servant_main(atlas, entry, enemy, attribute_override=override) for entry in roster
        ]
        raw_chain_bound = chain_upper_bound(atlas, roster)
        prune_ok = True
    except (KeyError, ValueError):
        prune_ok = False
    if prune_ok:
        # The bound is only valid when the per-servant main terms and the
        # chain bound are finite and nonnegative; otherwise pruning is
        # DISABLED and everything is enumerated.
        prune_active = (
            math.isfinite(raw_chain_bound)
            and raw_chain_bound >= 0.0
            and all(math.isfinite(m) and m >= 0.0 for m in mains)
        )
    if prune_active:
        chain_bound = _conservative(raw_chain_bound) + ROUNDING_ALLOWANCE
    stats["prune_active"] = prune_active
    top = []
    parked = []

    for i in range(n - 2):
        if max_cost is not None and roster[i].cost > max_cost:
            continue
        if prune_active and len(top) >= k:
            best_two = sorted((mains[index] for index in range(i + 1, n)), reverse=True)[:2]
            bound = mains[i] + sum(best_two) + chain_bound
            if bound < top[-1][0]:
                stats["prefixes_pruned"] += 1
                continue
        stats["prefixes_visited"] += 1
        for j in range(i + 1, n - 1):
            if max_cost is not None and roster[i].cost + roster[j].cost > max_cost:
                continue
            if prune_active and len(top) >= k:
                best_remaining = max((mains[index] for index in range(j + 1, n)), default=0.0)
                bound = mains[i] + mains[j] + best_remaining + chain_bound
                if bound < top[-1][0]:
                    stats["prefixes_pruned"] += 1
                    continue
            stats["prefixes_visited"] += 1
            for l in range(j + 1, n):
                party = (roster[i], roster[j], roster[l])
                if not _allowed(party, max_cost, required_class, support):
                    continue
                stats["combinations"] += 1
                ids = tuple(entry.svt_id for entry in party)
                score = party_score(atlas, party, enemy)
                if score is None:
                    parked.append(ids)
                else:
                    _insert(top, score, ids, k)
    return [_row(item, enemy) for item in top], sorted(parked), stats
