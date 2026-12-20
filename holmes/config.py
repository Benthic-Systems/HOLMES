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

from .errors import InputError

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
    try:
        with open(path, "r", encoding="utf-8") as fh:
            config = json.load(fh)
    except OSError as exc:
        raise InputError("cannot read config %s: %s" % (path, exc)) from exc
    except UnicodeDecodeError as exc:
        raise InputError("config %s is not valid UTF-8: %s" % (path, exc)) from exc
    except json.JSONDecodeError as exc:
        raise InputError("config %s is not valid JSON: %s" % (path, exc)) from exc
    if not isinstance(config, dict):
        raise InputError(
            "config root must be a JSON object, got %s" % type(config).__name__
        )
    config["_config_path"] = os.path.abspath(path)
    return config


def _is_non_empty_string(value):
    return isinstance(value, str) and bool(value.strip())


def _validate_entries(problems, entries, kind):
    """Shared id checks: every entry is an object with a unique id."""
    seen = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append(
                "%s %d must be an object, got %s" % (kind, index, type(entry).__name__)
            )
            continue
        entry_id = entry.get("id")
        if not _is_non_empty_string(entry_id):
            problems.append("%s %d must declare a non-empty string id" % (kind, index))
            continue
        if "@" in entry_id:
            problems.append(
                "%s id %r contains '@': composition identifiers ('party@scenario') "
                "would be ambiguous" % (kind, entry_id)
            )
        if entry_id in seen:
            problems.append(
                "%s id %r is declared more than once: result identifiers would be ambiguous"
                % (kind, entry_id)
            )
        seen.add(entry_id)


def validate_config(config):
    """Return a list of problems; empty means valid."""
    if not isinstance(config, dict):
        return ["config must be a JSON object, got %s" % type(config).__name__]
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
    if not isinstance(frozen, dict):
        problems.append("frozen_data must be an object")
        frozen = {}
    for key in FROZEN_DATA_KEYS:
        value = frozen.get(key)
        if not value:
            problems.append("frozen_data.%s is not set" % key)
        elif not isinstance(value, str):
            problems.append(
                "frozen_data.%s must be a string path, got %s" % (key, type(value).__name__)
            )
        elif not os.path.exists(value):
            problems.append("frozen_data.%s does not exist: %s" % (key, value))
    if "roster_path" in config:
        roster = config["roster_path"]
        if not isinstance(roster, str):
            problems.append(
                "roster_path must be a string path, got %s" % type(roster).__name__
            )
        elif not roster.strip():
            problems.append("roster_path must be a non-empty string path")
        elif not os.path.exists(roster):
            problems.append("roster_path does not exist: %s" % roster)

    parties = config.get("parties")
    if not isinstance(parties, list):
        problems.append("parties must be a list of party objects")
        parties = []
    elif not parties:
        problems.append("parties is empty: a ranking run needs at least one party")
    _validate_entries(problems, parties, "party")
    for index, party in enumerate(parties):
        if not isinstance(party, dict):
            continue
        name = party.get("id") if _is_non_empty_string(party.get("id")) else "#%d" % index
        servants = party.get("servants")
        if not isinstance(servants, list):
            problems.append("party %r must declare servants as a list" % name)
        elif len(servants) != 3:
            problems.append("party %r must declare exactly 3 servants" % name)
        elif not all(_is_non_empty_string(label) for label in servants):
            problems.append("party %r servants must be non-empty roster labels" % name)

    scenarios = config.get("scenarios")
    if not isinstance(scenarios, list):
        problems.append("scenarios must be a list of scenario objects")
        scenarios = []
    elif not scenarios:
        problems.append("scenarios is empty: a ranking run needs at least one scenario")
    _validate_entries(problems, scenarios, "scenario")
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            continue
        name = scenario.get("id") if _is_non_empty_string(scenario.get("id")) else "#%d" % index
        if not _is_non_empty_string(scenario.get("enemy_class")):
            problems.append("scenario %r has no enemy_class" % name)
        attribute = scenario.get("enemy_attribute")
        if attribute is not None and not _is_non_empty_string(attribute):
            problems.append("scenario %r enemy_attribute must be a string or null" % name)
    return problems
