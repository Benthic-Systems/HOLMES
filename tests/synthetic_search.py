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
- An UNKNOWN enemy attribute, or an identity the synthetic double cannot
  resolve, PARKS the party (score None). It is never guessed.
- top-K ranks SCORED parties by O1 descending, then by svtId tuple ascending;
  parked parties are reported separately, sorted by svtId tuple.
- The prune uses a STRICT upper-bound test (prune only when
  upper_bound < current K-th score), so a tied candidate with a smaller
  svtId tuple is never dropped.

The production ``holmes.search``, ``holmes.objective.rank``, the gate and all
frozen data are untouched.
"""

from dataclasses import dataclass
from itertools import combinations

from holmes import damage


class SearchInputError(ValueError):
    """Malformed synthetic roster or constraint input."""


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
        label=label or ("SYN-%d" % svt_id),
        svt_id=svt_id,
        atk_displayed=atk,
        class_name=class_name,
        attribute=attribute,
        cards=tuple(cards),
        cost=cost,
    )


def make_roster(entries):
    """Validate and order a synthetic roster (fail-closed, ascending svtId)."""
    roster = tuple(sorted(entries, key=lambda entry: entry.svt_id))
    ids = [entry.svt_id for entry in roster]
    if len(ids) != len(set(ids)):
        raise SearchInputError("duplicate servant identity in the synthetic roster")
    for entry in roster:
        if len(entry.cards) != 5:
            raise SearchInputError("servant %d must have exactly 5 cards" % entry.svt_id)
        if entry.cost < 0:
            raise SearchInputError("servant %d has a negative cost" % entry.svt_id)
    return roster


def servant_main(atlas, entry, enemy, random_mod=1.0):
    """Additive per-servant O1 main contribution (the prune bound basis)."""
    if enemy.attribute is None:
        raise ValueError("a known enemy attribute is required for the prune bound")
    rate = atlas.constant("ATTACK_RATE") / 1000.0
    attribute = atlas.attribute_relation(entry.attribute, enemy.attribute) / 1000.0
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
    """O1 mean for a party, or None (UNKNOWN / parked) - never a guess."""
    if enemy.attribute is None:
        return None
    try:
        return damage.main_term(atlas, party, enemy, 1.0) + damage.chain_term(atlas, party)
    except (KeyError, ValueError):
        return None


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


def _row(item):
    score, ids = item
    return {"svt_ids": list(ids), "o1": score}


def exhaustive_topk(atlas, roster, enemy, k, max_cost=None, required_class=None, support=None):
    """Reference: score every allowed combination, then rank and take top-K."""
    if k <= 0:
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
    return [_row(item) for item in scored[:k]], sorted(parked)


def pruned_topk(atlas, roster, enemy, k, max_cost=None, required_class=None, support=None):
    """Same result as exhaustive_topk, with a safe prefix upper-bound prune."""
    stats = {"combinations": 0, "prefixes_visited": 0, "prefixes_pruned": 0, "prune_active": False}
    if k <= 0:
        return [], [], stats
    n = len(roster)
    try:
        mains = [servant_main(atlas, entry, enemy) for entry in roster]
        prune_active = enemy.attribute is not None
    except (KeyError, ValueError):
        # A candidate the double cannot resolve: no prune, everything is
        # enumerated and parked by party_score.
        mains = [0.0] * n
        prune_active = False
    chain_bound = _conservative(chain_upper_bound(atlas, roster))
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
    return [_row(item) for item in top], sorted(parked), stats
