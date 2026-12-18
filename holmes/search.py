"""Search / ranking for HOLMES Phase 1 (declared compositions only).

Phase 1 does not brute-force the general roster: it scores the small set of
compositions and enemy scenarios declared in the config, ranks them by the
single objective O1, and emits every intermediate value with its verdict.
Fixed-slot output only; never adaptive in-window.
"""

from .objective import rank, score_composition
from .roster import party_by_labels


def build_scenarios(config):
    scenarios = []
    for row in config["scenarios"]:
        scenarios.append(
            {
                "id": row["id"],
                "enemy_class": row["enemy_class"],
                "attribute": row.get("enemy_attribute"),
                "source": row.get("source", "declared in config"),
            }
        )
    return scenarios


def run(config, roster, atlas, scenario_factory):
    """Score every declared composition against every declared scenario."""
    results = []
    for party_row in config["parties"]:
        party = party_by_labels(roster, party_row["servants"])
        for scenario_row in build_scenarios(config):
            scenario = scenario_factory(scenario_row)
            results.append(
                score_composition(
                    "%s@%s" % (party_row["id"], scenario.scenario_id),
                    party,
                    scenario,
                    atlas,
                )
            )
    return rank(results)
