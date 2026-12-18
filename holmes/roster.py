"""Frozen example roster for HOLMES Phase 1.

The roster file carries ONLY account-specific values (user-supplied in-game
displayed ATK/HP, marked R) plus labels and Atlas svtIds. Class, attribute,
deck and collection number are joined from frozen Atlas NiceServant data
(marked D). Everything the SAINTGRAPH gates or a hard limit blocks stays
None with status U - it is never guessed.

Source of the four ATK/HP values: team-comp spec section 7, "frozen/example
roster data from the on-disk locked-party values (Nemo 17,682 ATK/20,614 HP;
Santa 14,411/18,929; Noah 16,929/18,519; Takeru 19,095/20,379, Fou
included)". They are in-game DISPLAYED values: Fou is already inside them
(L-8 double-count risk), so no Fou field is added on top.
"""

import json

from .model import D, R, ServantSlot, U

CARD_KEY_TO_NAME = {"1": "arts", "2": "buster", "3": "quick"}

EXAMPLE_ROSTER_LABELS = {
    403700: "Nemo",
    405300: "Nemo Santa",
    405700: "Nemo Noah",
    105900: "Yamato Takeru",
}


def load_roster(path, atlas):
    """Load the example roster JSON and join frozen Atlas fields."""
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("account_id_recorded") is not False:
        raise ValueError("roster manifest must declare account_id_recorded: false")
    slots = []
    for record in data["servants"]:
        svt_id = int(record["svt_id"])
        nice = atlas.servant(svt_id)
        cards = tuple(CARD_KEY_TO_NAME[str(key)] for key in nice["cards"])
        if len(cards) != 5:
            raise ValueError("servant %s has %d cards, expected 5" % (svt_id, len(cards)))
        slot = ServantSlot(
            label=record.get("label") or EXAMPLE_ROSTER_LABELS.get(svt_id, str(svt_id)),
            svt_id=svt_id,
            atk_displayed=int(record["atk_displayed"]),
            hp_displayed=int(record["hp_displayed"]),
            class_name=nice["className"],
            attribute=nice["attribute"],
            cards=cards,
            collection_no=nice.get("collectionNo"),
            provenance={
                "atk_displayed": {
                    "status": R,
                    "provenance": record.get(
                        "atk_provenance",
                        "user in-game displayed ATK (Fou included), spec section 7",
                    ),
                },
                "hp_displayed": {
                    "status": R,
                    "provenance": record.get(
                        "hp_provenance",
                        "user in-game displayed HP (Fou included), spec section 7",
                    ),
                },
                "class_name": {"status": D, "provenance": "Atlas NiceServant className (frozen)"},
                "attribute": {"status": D, "provenance": "Atlas NiceServant attribute (frozen)"},
                "cards": {"status": D, "provenance": "Atlas NiceServant cards (frozen)"},
                "collection_no": {"status": D, "provenance": "Atlas NiceServant collectionNo (frozen)"},
                "fou_atk": {"status": U, "provenance": "included in displayed ATK; not separable (L-8)"},
                "fou_hp": {"status": U, "provenance": "included in displayed HP; not separable (L-8)"},
                "ce_atk": {"status": U, "provenance": "CE handling deferred; U-10 (L-8)"},
                "np_level": {"status": U, "provenance": "account state; SAINTGRAPH gates (L-7)"},
                "skill_levels": {"status": U, "provenance": "account state; SAINTGRAPH gates (L-7)"},
                "bond": {"status": U, "provenance": "account state; SAINTGRAPH gates (L-7)"},
            },
        )
        slots.append(slot)
    return slots


def party_by_labels(roster, labels):
    """Resolve a declared party (list of labels) to roster slots, in order."""
    by_label = {slot.label: slot for slot in roster}
    party = []
    for label in labels:
        if label not in by_label:
            raise KeyError("roster has no servant labelled %r" % label)
        party.append(by_label[label])
    if len(party) != 3:
        raise ValueError("a Phase 1 party must declare exactly 3 front-line servants")
    if len({slot.svt_id for slot in party}) != len(party):
        raise ValueError(
            "a party must declare distinct servants: the same servant cannot fill two slots"
        )
    return party
