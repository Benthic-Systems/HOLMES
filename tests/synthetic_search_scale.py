"""ISOLATED NON-PRODUCTION scale probe for the synthetic search experiment.

Measures the pruned top-K search (and the exhaustive reference where cheap)
on deterministic synthetic rosters. It says NOTHING about the game, a real
roster or Phase 2 performance: synthetic data, local CPU only, no device.

Run:
    python tests/synthetic_search_scale.py [sizes...]
"""

import os
import platform
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from holmes.model import EnemyScenario
from tests import synthetic_search as experiment
from tests.synthetic_atlas import SyntheticAtlas

CLASSES = ["saber", "archer", "lancer", "rider", "caster", "berserker"]
ATTRIBUTES = ["human", "sky", "earth", "star", "beast"]
CARD_TYPES = ["buster", "arts", "quick"]
ENEMY = EnemyScenario("SCALE", "berserker", "human", "synthetic scale probe")
SEED = 20261217


def synthetic_roster(size, seed=SEED):
    """Deterministic synthetic roster of ``size`` distinct entries."""
    rng = random.Random(seed)
    entries = []
    for index in range(size):
        atk = rng.randrange(1000, 30000)
        class_name = rng.choice(CLASSES)
        attribute = rng.choice(ATTRIBUTES)
        cards = [rng.choice(CARD_TYPES) for _ in range(5)]
        entries.append(experiment.make_entry(index, atk, class_name, attribute, cards))
    return experiment.make_roster(entries)


def measure(size, k=3, exhaustive_limit=40, atlas=None):
    """Return one measurement row for a roster of ``size``."""
    atlas = atlas or SyntheticAtlas()
    roster = synthetic_roster(size)
    total = size * (size - 1) * (size - 2) // 6
    started = time.perf_counter()
    top, _parked, stats = experiment.pruned_topk(atlas, roster, ENEMY, k)
    elapsed = time.perf_counter() - started
    row = {
        "size": size,
        "combinations_total": total,
        "k": k,
        "scored": stats["combinations"],
        "prefixes_visited": stats["prefixes_visited"],
        "prefixes_pruned": stats["prefixes_pruned"],
        "elapsed_s": elapsed,
        "exhaustive": None,
        "matches_exhaustive": None,
    }
    if size <= exhaustive_limit:
        started = time.perf_counter()
        reference, _parked_ref = experiment.exhaustive_topk(atlas, roster, ENEMY, k)
        row["exhaustive"] = {
            "elapsed_s": time.perf_counter() - started,
            "equal": reference == top,
        }
        row["matches_exhaustive"] = reference == top
    return row


def main(argv):
    sizes = [int(value) for value in argv[1:]] or [20, 40, 80]
    print("host: %s" % platform.platform())
    print("processor: %s | cpus: %s" % (platform.processor(), os.cpu_count()))
    print("python: %s" % sys.version.split()[0])
    print("constraints: synthetic data only; single process; no device; seed %d; K=3" % SEED)
    print()
    header = "size  combos      scored    pref_vis  pref_pruned  pruned_s  exhaustive_s  equal"
    print(header)
    for size in sizes:
        row = measure(size)
        exhaustive = row["exhaustive"]
        print(
            "%4d  %9d  %8d  %8d  %11d  %8.3f  %12s  %s"
            % (
                row["size"],
                row["combinations_total"],
                row["scored"],
                row["prefixes_visited"],
                row["prefixes_pruned"],
                row["elapsed_s"],
                ("%.3f" % exhaustive["elapsed_s"]) if exhaustive else "n/a",
                row["matches_exhaustive"] if exhaustive else "n/a",
            )
        )


if __name__ == "__main__":
    main(sys.argv)
