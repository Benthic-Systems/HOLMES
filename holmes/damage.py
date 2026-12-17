"""Card-damage engine for HOLMES O1 (expected damage per turn).

Reproduces the frozen damage model
(``zerosail-damage-model-ideal-window-2026-12-16.md``, SHA-256
4AB00563...DBE34) exactly for the cards-only policy:

  damage for one card =
    servantAtk
    * npDamageMultiplier              (1 for normal cards; NPs not modelled)
    * (firstCardBonus + cardDamageValue * max(1 + cardMod, 0))
    * classAtkBonus
    * triangleModifier
    * attributeModifier
    * randomModifier                  (0.9 .. 1.1)
    * 0.23                            (ATTACK_RATE 230)
    * max(1 + atkMod - defMod, 0)     (1.0; no buffs/debuffs)
    * criticalModifier                (1.0; no crits - L-3)
    ... (remaining terms 1.0; no super-effective, no flat adds)

  then floor(max(damage, 0)).

Policy (all declared assumptions, none silently chosen):

* Window A / cards-only: no skills, no NP, no Mystic Code taps, no
  Command Spell, no crit selection, no buffs or debuffs.
* servantAtk is the in-game DISPLAYED ATK (Fou included). Whether an
  equipped CE ATK is inside servantAtk is UNFETCHED (U-10 / L-8), so CE
  ATK is not modelled; the roster records it as U.
* Deck: three cards per turn from the party's 15-card deck, shuffled
  uniformly. The exact sequence is L-4 (not computable); the EXPECTATION
  over the shuffle is computed: each card is marginally uniform over the
  15 cards at every position, so E[damage] = (1/15) * sum over cards of
  sum over positions of the per-card term.
* Buster chain: the flat chain term (0.2 * ATK per Buster card when all
  three cards are Buster) is expected with the frozen report's
  independent-position approximation P = (B/15)^3 and the mean ATK of the
  Buster cards in the deck. For a thirds deck this is exactly the frozen
  report's ATK * 0.6 / 27 = ATK * 0.02222.
* firstCardBonus follows the frozen report's implementation: the card
  factor is (addAtk + adjustAtk) / 1000 for the card itself. The frozen
  report does not propagate the first card's addAtk to the other two
  cards of the chain; HOLMES reproduces that arithmetic for V4 and emits
  the full-propagation variant only as a labelled, unvalidated
  sensitivity (never as the primary number).
* Random and attribute are bands: random 0.9/1.0/1.1 always; attribute
  0.9/1.0/1.1 when the enemy attribute is UNKNOWN, exact when it is known.
  The Buster-chain flat term is outside both (per the frozen report).
* Crits are excluded (L-3: star-to-crit conversion undefined), passives and
  support effects are unmodelled (L-5: at least +/-40% worst case), enemy
  defence buffs are unmodelled (L-6).

No performance, FPS, gauge or A-vs-B claim is made by this module.
"""

from .model import CARD_TYPE_NAMES

POSITIONS = (1, 2, 3)


def _card_factor(atlas, card_type, position):
    entry = atlas.card(card_type, position)
    return (entry.get("addAtk", 0) + entry.get("adjustAtk", 0)) / 1000.0


def _class_rate(atlas, class_name):
    return atlas.class_attack_rate(class_name) / 1000.0


def _triangle(atlas, attacker_class, defender_class):
    return atlas.class_relation(attacker_class, defender_class) / 1000.0


def _attribute(atlas, attacker_attribute, defender_attribute):
    return atlas.attribute_relation(attacker_attribute, defender_attribute) / 1000.0


def _attack_rate(atlas):
    return atlas.constant("ATTACK_RATE") / 1000.0


def deck_cards(party):
    """The 15-card deck as (servant, card_type) tuples, one per card."""
    cards = []
    for servant in party:
        for card_type in servant.cards:
            cards.append((servant, card_type))
    return cards


def _attribute_factor(atlas, servant, enemy, attribute_override):
    if enemy.attribute is not None:
        return _attribute(atlas, servant.attribute, enemy.attribute)
    # UNKNOWN enemy attribute: the caller supplies the band value and this
    # is never guessed from the servant's own attribute.
    return attribute_override


def main_term(atlas, party, enemy, random_mod=1.0, attribute_override=None):
    """Expected 3-card main damage term for one turn.

    ``attribute_override`` is required only when the enemy attribute is
    UNKNOWN (band 0.9 / 1.0 / 1.1); it is ignored when the attribute is
    known, because then the per-servant modifier is exact.
    """
    cards = deck_cards(party)
    if len(cards) != 15:
        raise ValueError("a 3-servant party deck must have 15 cards, got %d" % len(cards))
    if enemy.attribute is None and attribute_override is None:
        raise ValueError(
            "enemy attribute is UNKNOWN; a declared band value (0.9/1.0/1.1) is required"
        )
    rate = _attack_rate(atlas)
    total = 0.0
    for servant, card_type in cards:
        attr = _attribute_factor(atlas, servant, enemy, attribute_override)
        tri = _triangle(atlas, servant.class_name, enemy.enemy_class)
        cls = _class_rate(atlas, servant.class_name)
        for position in POSITIONS:
            factor = _card_factor(atlas, card_type, position)
            total += (
                servant.atk_displayed
                * factor
                * cls
                * tri
                * attr
                * random_mod
                * rate
            )
    return total / 15.0


def chain_term(atlas, party):
    """Expected Buster-chain flat term (outside random/class/attribute)."""
    buster_atk = [s.atk_displayed for s in party for t in s.cards if t == "buster"]
    buster_count = len(buster_atk)
    if buster_count == 0:
        return 0.0
    mean_buster_atk = sum(buster_atk) / buster_count
    prob = (buster_count / 15.0) ** 3
    buster_chain_rate = atlas.constant("CHAINBONUS_BUSTER_RATE") / 1000.0
    return buster_chain_rate * 3.0 * mean_buster_atk * prob


def first_card_bonus_sensitivity(atlas, party, enemy):
    """Unvalidated sensitivity: full first-card addAtk propagation.

    The frozen damage model folds the first card's addAtk into that card's
    own factor only. The fetched formula adds firstCardBonus to every card
    of the chain. This function returns the difference (propagated minus
    frozen) for the main term at mean random, as a LABELLED sensitivity -
    it is not validated by V1-V8 and is never used for ranking.

    Under a uniform shuffle every card is marginally uniform at every
    position, so

      delta = (1/15) * sum_c addAtk(c) * 3 * (1/15) * sum_c ATK*cls*tri*attr * rate
    """
    cards = deck_cards(party)
    rate = _attack_rate(atlas)
    first_add_sum = sum(atlas.card(card_type, 1).get("addAtk", 0) / 1000.0 for _s, card_type in cards)
    per_card_damage = 0.0
    for servant, _card_type in cards:
        tri = _triangle(atlas, servant.class_name, enemy.enemy_class)
        cls = _class_rate(atlas, servant.class_name)
        attr = (
            _attribute(atlas, servant.attribute, enemy.attribute)
            if enemy.attribute is not None
            else 1.0
        )
        per_card_damage += servant.atk_displayed * cls * tri * attr * rate
    per_card_damage /= 15.0
    return (first_add_sum / 15.0) * 3.0 * per_card_damage


def turn_damage(atlas, party, enemy):
    """O1 band for one composition against one declared enemy scenario.

    Returns a dict with the main term (random and attribute bands), the
    Buster-chain term, the total band, and the basis of each factor. All
    values are model expectations, not measurements.
    """
    attr_values = [0.9, 1.0, 1.1] if enemy.attribute is None else [None]
    if enemy.attribute is None:
        main_mean = main_term(atlas, party, enemy, 1.0, 1.0)
        main_min = main_term(atlas, party, enemy, 0.9, 0.9)
        main_max = main_term(atlas, party, enemy, 1.1, 1.1)
        attribute_basis = "UNKNOWN enemy attribute: band 0.9 / 1.0 / 1.1 (L-5)"
    else:
        main_mean = main_term(atlas, party, enemy, 1.0)
        main_min = main_term(atlas, party, enemy, 0.9)
        main_max = main_term(atlas, party, enemy, 1.1)
        attribute_basis = (
            "enemy attribute %s known from frozen quest data: exact per-servant modifier"
            % enemy.attribute
        )
    chain = chain_term(atlas, party)
    return {
        "main_term_mean_random": round(main_mean, 3),
        "main_term_min_random": round(main_min, 3),
        "main_term_max_random": round(main_max, 3),
        "chain_term": round(chain, 3),
        "mean": round(main_mean + chain, 3),
        "min": round(main_min + chain, 3),
        "max": round(main_max + chain, 3),
        "random_band": [0.9, 1.0, 1.1],
        "attribute_band": attr_values,
        "attribute_basis": attribute_basis,
        "rounding": (
            "model expectation rounded to 3 decimals; the frozen damage model "
            "rounds to nearest 1 and floors per card in-game (< 3 per turn difference). "
            "Dominant real uncertainty is unmodelled (L-3 crits, L-5 passives at least "
            "+/-40%, L-6 enemy defence): no false precision is claimed."
        ),
    }


def per_servant_contributions(atlas, party, enemy):
    """Descriptive per-servant share of the O1 main and chain terms."""
    rate = _attack_rate(atlas)
    rows = []
    chain = chain_term(atlas, party)
    buster_atk_total = sum(s.atk_displayed for s in party for t in s.cards if t == "buster")
    for servant in party:
        attr = (
            _attribute(atlas, servant.attribute, enemy.attribute)
            if enemy.attribute is not None
            else 1.0
        )
        tri = _triangle(atlas, servant.class_name, enemy.enemy_class)
        cls = _class_rate(atlas, servant.class_name)
        main = 0.0
        for card_type in servant.cards:
            for position in POSITIONS:
                main += servant.atk_displayed * _card_factor(atlas, card_type, position) * cls * tri * attr * rate
        main /= 15.0
        buster_atk = sum(servant.atk_displayed for t in servant.cards if t == "buster")
        chain_share = (
            chain * buster_atk / buster_atk_total if buster_atk_total else 0.0
        )
        counts = {name: 0 for name in CARD_TYPE_NAMES}
        for t in servant.cards:
            counts[t] += 1
        rows.append(
            {
                "label": servant.label,
                "svt_id": servant.svt_id,
                "class_name": servant.class_name,
                "attribute": servant.attribute,
                "atk_displayed": servant.atk_displayed,
                "cards": counts,
                "main_term_share": round(main, 3),
                "chain_term_share": round(chain_share, 3),
                "triangle_vs_enemy": tri,
                "attribute_vs_enemy": attr if enemy.attribute is not None else "band",
            }
        )
    return rows
