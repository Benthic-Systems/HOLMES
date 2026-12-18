"""Config loading and validation for HOLMES.

The config declares the single objective (O1), the frozen Atlas snapshot
directories, the example roster, the compositions and the enemy scenarios.
Nothing is fetched: every path is a local frozen input.

Offline consent gate: the config must set ``consent_offline_only`` true.
There is no live/device mode in HOLMES - it is a planner, not a driver -
so any device/adb/emulator key is rejected rather than ignored.
"""

import json
import os

FORBIDDEN_KEYS = ("adb", "device", "emulator", "serial", "live_taps", "vm", "qemu")
REQUIRED_KEYS = (
    "objective",
    "roster_path",
    "frozen_data",
    "parties",
    "scenarios",
    "consent_offline_only",
)
FROZEN_DATA_KEYS = (
    "atlas_constants_dir",
    "servant_nice_dir",
    "quest_nice_dir",
    "ce_dir",
    "mechanics_facts_tsv",
)


def load_config(path):
    with open(path, "r", encoding="utf-8") as fh:
        config = json.load(fh)
    config["_config_path"] = os.path.abspath(path)
    return config


def validate_config(config):
    """Return a list of problems; empty means valid."""
    problems = []
    for key in REQUIRED_KEYS:
        if key not in config:
            problems.append("missing required key %r" % key)
    if config.get("consent_offline_only") is not True:
        problems.append("consent_offline_only must be true: HOLMES is offline-only")
    for key in FORBIDDEN_KEYS:
        if key in config:
            problems.append(
                "key %r is not allowed: HOLMES is an offline planner, not a driver" % key
            )
    if config.get("objective") not in (None, "O1"):
        problems.append("objective %r: only O1 is declared" % config.get("objective"))
    if config.get("weights"):
        problems.append("weights declared: no weighted sum is adopted")
    if config.get("weighted_sum") not in (None, False):
        problems.append("weighted_sum is declared but no weighted sum is adopted")
    frozen = config.get("frozen_data") or {}
    for key in FROZEN_DATA_KEYS:
        value = frozen.get(key)
        if not value:
            problems.append("frozen_data.%s is not set" % key)
        elif not os.path.exists(value):
            problems.append("frozen_data.%s does not exist: %s" % (key, value))
    roster = config.get("roster_path")
    if roster and not os.path.exists(roster):
        problems.append("roster_path does not exist: %s" % roster)
    for party in config.get("parties") or []:
        if len(party.get("servants") or []) != 3:
            problems.append("party %r must declare exactly 3 servants" % party.get("id"))
    for scenario in config.get("scenarios") or []:
        if not scenario.get("enemy_class"):
            problems.append("scenario %r has no enemy_class" % scenario.get("id"))
    return problems
