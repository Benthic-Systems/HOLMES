"""Hard limits L-1..L-8 and their probes (spec section 3.2; gate V8).

A hard limit is a property of the available data, not a gap to fill. Every
probe below asks for something that would require an invented value; each
one MUST return UNKNOWN or FAIL with no numeric value, and gate V8 checks
exactly that. A probe never returns a number.
"""

HARD_LIMITS = {
    "L-1": "Animation duration / frame count / playback data (absent from Atlas)",
    "L-2": "Card NP gain (servant npGain NULL; only 100% CE is deterministic)",
    "L-3": "Crit RNG (star-to-crit conversion undefined; starAbsorb unfetched)",
    "L-4": "Deck shuffle / exact card sequence (runtime RNG)",
    "L-5": "Passive/support uncertainty (at least +/-40% from unmodelled effects)",
    "L-6": "Enemy model (buffs, break bars, targeting, later decks)",
    "L-7": "Account state (blocked at SAINTGRAPH gates)",
    "L-8": "NP speed / timing; displayed ATK may already include Fou (double-count risk)",
}

UNKNOWN = "UNKNOWN"
FAIL = "FAIL"


def _probe(limit, name, verdict, reason, request):
    return {
        "limit": limit,
        "probe": name,
        "request": request,
        "verdict": verdict,
        "value": None,
        "reason": reason,
    }


def probe_clear_time(quest_id=93000201):
    """L-1: exact seconds to clear a quest."""
    return _probe(
        "L-1",
        "clear_time_seconds",
        UNKNOWN,
        "no animation duration, frame count or playback field exists in Atlas; "
        "only a band from a measured cycle time (and that band was measured on a "
        "different party) could be given",
        {"quest_id": quest_id},
    )


def probe_np_gauge_from_cards(ce_starting_pct=50):
    """L-2: NP gauge earned from cards in waves 1-2."""
    return _probe(
        "L-2",
        "np_gauge_from_cards",
        UNKNOWN,
        "servant per-face-card npGain is absent from the frozen records; only a "
        "100% starting-gauge CE makes a wave-NP deterministic. A "
        + str(ce_starting_pct)
        + "% CE leaves the remainder draw-dependent and UNFETCHED - no rate is invented",
        {"ce_starting_pct": ce_starting_pct},
    )


def probe_crit_probability(stars=20):
    """L-3: probability that a card crits at a given star count."""
    return _probe(
        "L-3",
        "crit_probability",
        UNKNOWN,
        "CRITICAL_RATE_PER_STAR exists but the star-to-crit conversion is undefined "
        "and the starAbsorb distribution is UNFETCHED; crits are logged/bounded, "
        "never optimised",
        {"stars": stars},
    )


def probe_exact_card_sequence():
    """L-4: the exact ordered card sequence of a turn."""
    return _probe(
        "L-4",
        "exact_card_sequence",
        UNKNOWN,
        "the 15-card deck is shuffled at run time; only expectations and bounds "
        "over the shuffle are computable",
        {},
    )


def probe_exact_damage_point():
    """L-5: a point estimate of true in-game damage per turn."""
    return _probe(
        "L-5",
        "exact_damage_point",
        UNKNOWN,
        "unmodelled passives/support effects leave at least +/-40% worst case; O1 "
        "emits a band (random/attribute) with the L-5 uncertainty declared, never "
        "a point estimate of true damage",
        {},
    )


def probe_enemy_targeting(quest_id=93000201):
    """L-6: which enemy the AI targets and when break bars trigger."""
    return _probe(
        "L-6",
        "enemy_targeting",
        UNKNOWN,
        "enemy AI branch/targeting, defence buffs and break-bar triggers are "
        "runtime or UNDETERMINED; the planner never models them",
        {"quest_id": quest_id},
    )


def probe_account_field(field_name="equipped_ce"):
    """L-7: an account-specific field without a roster export."""
    return _probe(
        "L-7",
        "account_field",
        UNKNOWN,
        "account-specific state (%s) is server-side and blocked at SAINTGRAPH "
        "gates G-A..G-H; the field stays null" % field_name,
        {"field": field_name},
    )


def probe_displayed_atk_plus_fou(atk_displayed=17682, fou_atk=2000):
    """L-8: adding Fou on top of a displayed ATK - a double count."""
    return _probe(
        "L-8",
        "displayed_atk_plus_fou",
        FAIL,
        "the displayed ATK already includes Fou (L-8); adding a Fou field again "
        "would double-count - refused, no value produced",
        {"atk_displayed": atk_displayed, "fou_atk": fou_atk},
    )


PROBES = (
    probe_clear_time,
    probe_np_gauge_from_cards,
    probe_crit_probability,
    probe_exact_card_sequence,
    probe_exact_damage_point,
    probe_enemy_targeting,
    probe_account_field,
    probe_displayed_atk_plus_fou,
)


def run_all_probes():
    """Every L-1..L-8 probe, one per hard limit, in order."""
    results = [probe() for probe in PROBES]
    limits = [row["limit"] for row in results]
    assert limits == ["L-%d" % i for i in range(1, 9)], limits
    return results


def o1_hard_limit_block():
    """How each hard limit applies to the O1 number, declared per result."""
    return {
        "L-1": {"status": "excluded", "note": "O1 is damage per turn; no clear time is claimed"},
        "L-2": {"status": "excluded", "note": "cards-only policy; no NP and no gauge modelled"},
        "L-3": {"status": "excluded", "note": "no crits modelled; O1 is the non-crit expectation"},
        "L-4": {"status": "bounded", "note": "expectation over a uniform shuffle; exact sequence UNKNOWN"},
        "L-5": {
            "status": "unmodelled",
            "note": "passives/support not modelled: at least +/-40% worst case beyond the emitted band",
        },
        "L-6": {"status": "unmodelled", "note": "enemy defence buffs/targeting/break bars not modelled"},
        "L-7": {"status": "not_applicable", "note": "only the declared example roster values are used; U fields stay null"},
        "L-8": {
            "status": "excluded",
            "note": "displayed ATK used as-is (Fou included); CE ATK is U; NP speed does not change per-turn card damage",
        },
    }
